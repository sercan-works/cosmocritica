import uuid
from datetime import timedelta

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cosmocritica.activity.bots import is_bot
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.activity.visitors import COOKIE, LANDING_COOKIE, read_cookie
from cosmocritica.core.testing import BOT_UA, BROWSER_UA, signed_visitor_cookie

pytestmark = pytest.mark.django_db


def _cookie_id(response) -> uuid.UUID:
    morsel = response.cookies[COOKIE]
    from django.core import signing

    from cosmocritica.activity.visitors import SALT

    return uuid.UUID(signing.get_cookie_signer(salt=SALT).unsign(morsel.value))


@pytest.mark.parametrize(
    ("ua", "bot"),
    [
        (BROWSER_UA, False),
        (BOT_UA, True),
        ("curl/8.7.1", True),
        ("python-requests/2.32", True),
        ("", True),
        ("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126.0 Mobile Safari/537.36", False),
    ],
)
def test_bot_detection(ua, bot):
    assert is_bot(ua) is bot


def test_first_visit_sets_cookie_but_creates_no_visitor_row(client):
    response = client.get("/")
    assert response.status_code == 200
    visitor_id = _cookie_id(response)
    assert response.cookies[COOKIE]["httponly"]
    assert LANDING_COOKIE in response.cookies
    assert Visitor.objects.count() == 0  # lazy: created on the first meaningful event
    log = ActivityLog.objects.get()
    assert log.event == EventType.PAGE_VIEW
    assert log.visitor_id == visitor_id
    assert log.status_code == 200


def test_bot_gets_no_cookie_no_row_no_log():
    client = Client(headers={"user-agent": BOT_UA})
    response = client.get("/")
    assert response.status_code == 200
    assert COOKIE not in response.cookies
    assert Visitor.objects.count() == 0
    assert ActivityLog.objects.count() == 0


def test_forged_cookie_is_replaced(client):
    real = uuid.uuid4()
    forged = signed_visitor_cookie(real)[:-4] + "abcd"
    client.cookies[COOKIE] = forged
    response = client.get("/")
    new_id = _cookie_id(response)
    assert new_id != real
    assert ActivityLog.objects.get().visitor_id == new_id


def test_valid_cookie_is_kept(client):
    vid = uuid.uuid4()
    client.cookies[COOKIE] = signed_visitor_cookie(vid)
    response = client.get("/")
    assert COOKIE not in response.cookies  # nothing to refresh
    assert ActivityLog.objects.get().visitor_id == vid


def test_page_view_costs_at_most_two_writes(client):
    vid = uuid.uuid4()
    Visitor.objects.create(id=vid, last_seen_at=timezone.now() - timedelta(hours=1))
    client.cookies[COOKIE] = signed_visitor_cookie(vid)
    with CaptureQueriesContext(connection) as ctx:
        client.get("/")
    writes = [
        q["sql"] for q in ctx.captured_queries if q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE"))
    ]
    assert len(writes) <= 2, writes
    visitor = Visitor.objects.get(pk=vid)
    assert visitor.page_views == 1
    assert visitor.last_seen_at > timezone.now() - timedelta(minutes=1)


def test_recent_visitor_last_seen_not_rewritten(client):
    vid = uuid.uuid4()
    seen = timezone.now() - timedelta(minutes=1)
    Visitor.objects.create(id=vid, last_seen_at=seen)
    client.cookies[COOKIE] = signed_visitor_cookie(vid)
    client.get("/")
    visitor = Visitor.objects.get(pk=vid)
    assert visitor.page_views == 1
    assert visitor.last_seen_at == seen


@pytest.mark.parametrize("path", ["/saglik/", "/api/v1/geo/cities/?q=iz", "/yonetim/login/"])
def test_machine_and_admin_paths_are_not_page_views(client, path):
    client.get(path)
    assert not ActivityLog.objects.filter(event=EventType.PAGE_VIEW).exists()


def test_htmx_and_post_are_not_page_views(client):
    client.get("/", headers={"hx-request": "true"})
    client.post("/", {})
    assert not ActivityLog.objects.filter(event=EventType.PAGE_VIEW).exists()


def test_404_is_not_a_page_view(client):
    client.get("/yok-boyle-bir-sayfa/")
    assert not ActivityLog.objects.exists()


def test_read_cookie_rejects_garbage(rf):
    request = rf.get("/")
    request.COOKIES[COOKIE] = "not-a-signed-value"
    assert read_cookie(request) is None
