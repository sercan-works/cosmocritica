"""Anonymous → account ownership, across the three device scenarios."""

import uuid

import pytest
from django.core import signing
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.activity.visitors import COOKIE, SALT
from cosmocritica.charts.models import Chart, Person
from cosmocritica.core.testing import person_fields, signed_visitor_cookie

pytestmark = pytest.mark.django_db

PASSWORD = "Kozmik-Harita-2026!"


def cookie_id(response) -> uuid.UUID:
    return uuid.UUID(signing.get_cookie_signer(salt=SALT).unsign(response.cookies[COOKIE].value))


def anonymous_work(client, **visitor_fields):
    """A browser that already made a person and a chart without an account."""
    vid = uuid.uuid4()
    visitor = Visitor.objects.create(id=vid, **visitor_fields)
    client.cookies[COOKIE] = signed_visitor_cookie(vid)
    person = Person.objects.create(**person_fields(visitor=visitor))
    chart = Chart.objects.create(module="testmod", kind="single", title="Anonim", visitor=visitor)
    chart.members.create(person=person)
    return visitor, person, chart


def test_signup_claims_anonymous_charts(client):
    visitor, person, chart = anonymous_work(client)
    response = client.post(
        reverse("account_signup"), {"email": "Yeni@Example.com", "password1": PASSWORD, "password2": PASSWORD}
    )
    assert response.status_code == 302, response.content.decode()[:500]
    user = User.objects.get(email="yeni@example.com")
    person.refresh_from_db()
    chart.refresh_from_db()
    visitor.refresh_from_db()
    assert person.owner == user
    assert chart.owner == user
    assert visitor.user == user
    assert ActivityLog.objects.filter(event=EventType.SIGNUP, user=user).exists()
    login = ActivityLog.objects.get(event=EventType.LOGIN, user=user)
    assert login.metadata == {"claimed_people": 1, "claimed_charts": 1, "new_identity": False}


def test_login_claims_anonymous_charts(client):
    user = User.objects.create_user("ayse@example.com", PASSWORD)
    _, person, chart = anonymous_work(client)
    response = client.post(reverse("account_login"), {"login": "ayse@example.com", "password": PASSWORD})
    assert response.status_code == 302
    person.refresh_from_db()
    chart.refresh_from_db()
    assert person.owner == user
    assert chart.owner == user
    user.refresh_from_db()
    assert user.last_seen_at is not None


def test_shared_device_keeps_previous_owners_data_and_starts_new_identity(client):
    first = User.objects.create_user("ilk@example.com", PASSWORD)
    second = User.objects.create_user("ikinci@example.com", PASSWORD)
    visitor, person, chart = anonymous_work(client, user=first)

    response = client.post(reverse("account_login"), {"login": "ikinci@example.com", "password": PASSWORD})
    assert response.status_code == 302
    new_vid = cookie_id(response)
    assert new_vid != visitor.pk
    person.refresh_from_db()
    chart.refresh_from_db()
    assert person.owner == first
    assert chart.owner == first
    assert Visitor.objects.get(pk=new_vid).user == second
    login = ActivityLog.objects.get(event=EventType.LOGIN, user=second)
    assert login.metadata["new_identity"] is True
    assert login.metadata["claimed_people"] == 0


def test_logout_rotates_identity(client):
    user = User.objects.create_user("ayse@example.com", PASSWORD)
    visitor, _, chart = anonymous_work(client)
    client.post(reverse("account_login"), {"login": "ayse@example.com", "password": PASSWORD})
    response = client.post(reverse("account_logout"))
    assert response.status_code == 302
    assert cookie_id(response) != visitor.pk
    assert ActivityLog.objects.filter(event=EventType.LOGOUT, user=user).exists()
    # The (now account-owned) chart is no longer visible to the logged-out browser.
    assert client.get(chart.get_absolute_url()).status_code == 404


def test_failed_login_is_logged_without_creating_a_visitor(client):
    User.objects.create_user("ayse@example.com", PASSWORD)
    client.post(reverse("account_login"), {"login": "ayse@example.com", "password": "yanlis-sifre-123"})
    log = ActivityLog.objects.get(event=EventType.LOGIN_FAILED)
    assert log.metadata["email"] == "ayse@example.com"
    assert Visitor.objects.count() == 0
