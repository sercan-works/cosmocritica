import uuid
from datetime import UTC, date, datetime, time

import pytest
from django.db import IntegrityError, transaction

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.activity.visitors import COOKIE
from cosmocritica.astro.timeutil import AmbiguousTimeError, LocalTimeStatus, NonexistentTimeError
from cosmocritica.charts.models import Chart, Person, Role, TimeAccuracy, Visibility
from cosmocritica.charts.services import BirthData, MemberSpec, Owner, begin_chart, save_chart, upsert_person
from cosmocritica.core.testing import make_request, person_fields, signed_visitor_cookie

pytestmark = pytest.mark.django_db


def birth(**overrides) -> BirthData:
    fields = {
        "name": "Ayşe",
        "birth_date": date(1985, 6, 15),
        "birth_time": time(14, 30),
        "place_label": "İzmir, Türkiye",
        "latitude": 38.41272,
        "longitude": 27.13838,
        "tz_name": "Europe/Istanbul",
        "country_code": "TR",
    }
    return BirthData(**(fields | overrides))


def anon(vid=None):
    request = make_request(visitor_id=vid or uuid.uuid4())
    return request, Owner.from_request(request)


# --- BirthData -----------------------------------------------------------------


def test_resolution_of_summer_time_in_izmir():
    res = birth().resolve()
    assert res.utc == datetime(1985, 6, 15, 11, 30, tzinfo=UTC)
    assert res.offset_minutes == 180
    assert res.status == LocalTimeStatus.NORMAL


def test_unknown_time_uses_local_noon():
    data = birth(birth_time=None, time_accuracy=TimeAccuracy.UNKNOWN)
    assert data.effective_time == time(12, 0)
    assert data.resolve().utc.hour == 9


def test_ambiguous_and_nonexistent_times_raise():
    with pytest.raises(AmbiguousTimeError):
        birth(birth_date=date(2015, 11, 8), birth_time=time(3, 30)).resolve()
    with pytest.raises(NonexistentTimeError):
        birth(birth_date=date(2011, 3, 28), birth_time=time(3, 30)).resolve()


def test_fingerprint_ignores_name_spacing_and_case_only():
    assert birth(name="  ayşe ").fingerprint() == birth(name="AYŞE").fingerprint()
    assert birth().fingerprint() != birth(birth_time=time(14, 31)).fingerprint()


# --- People --------------------------------------------------------------------


def test_upsert_person_dedupes_within_owner_only():
    request, owner = anon()
    first, created = upsert_person(owner, birth(), request=request)
    again, created_again = upsert_person(owner, birth(name="ayşe"), request=request)
    assert created
    assert not created_again
    assert again.pk == first.pk
    assert first.birth_utc == datetime(1985, 6, 15, 11, 30, tzinfo=UTC)
    assert first.tzdb_version
    assert first.created_ip == "127.0.0.1"

    other_request, other_owner = anon()
    other, other_created = upsert_person(other_owner, birth(), request=other_request)
    assert other_created
    assert other.pk != first.pk


def test_unknown_time_person_is_stored_without_time():
    request, owner = anon()
    person, _ = upsert_person(
        owner, birth(birth_time=time(9, 0), time_accuracy=TimeAccuracy.UNKNOWN), request=request
    )
    assert person.birth_time is None
    assert person.time_accuracy == TimeAccuracy.UNKNOWN


def test_person_needs_owner_or_visitor():
    with pytest.raises(IntegrityError), transaction.atomic():
        Person.objects.create(**person_fields())


def test_person_birth_date_must_be_in_ephemeris_range():
    visitor = Visitor.objects.create()
    with pytest.raises(IntegrityError), transaction.atomic():
        Person.objects.create(**person_fields(visitor=visitor, birth_date=date(1700, 1, 1)))


# --- Charts --------------------------------------------------------------------


def _chart(request, owner, n=1, kind="single", **kwargs):
    people = [upsert_person(owner, birth(name=f"Kişi {i}"), request=request)[0] for i in range(n)]
    roles = [Role.SELF, Role.MOTHER, Role.FATHER, Role.CHILD, Role.SIBLING]
    return save_chart(
        request,
        owner,
        module="testmod",
        kind=kind,
        title=kwargs.pop("title", "Test haritası"),
        members=[MemberSpec(p, roles[i % len(roles)]) for i, p in enumerate(people)],
        **kwargs,
    )


def test_save_chart_logs_and_counts(fake_module):
    request, owner = anon()
    chart = _chart(request, owner)
    assert chart.module == "testmod"
    assert chart.owner is None
    assert chart.visitor_id == request.visitor_id
    assert [m.role for m in chart.members_ordered] == [Role.SELF]
    log = ActivityLog.objects.get(event=EventType.CHART_CREATED)
    assert log.chart == chart
    assert log.person == chart.people.get()
    assert log.object_type == "testmod.single"
    assert log.metadata["members"][0]["name"] == "Kişi 0"
    assert Visitor.objects.get(pk=request.visitor_id).charts_created == 1


def test_member_count_is_validated(fake_module):
    request, owner = anon()
    with pytest.raises(ValueError, match="needs 3–5 people"):
        _chart(request, owner, n=2, kind="group")
    with pytest.raises(ValueError, match="needs 3–5 people"):
        _chart(request, owner, n=6, kind="group")
    chart = _chart(request, owner, n=3, kind="group")
    assert [m.role for m in chart.members_ordered] == [Role.SELF, Role.MOTHER, Role.FATHER]


def test_begin_chart_returns_owner_with_visitor_row(fake_module):
    request = make_request(visitor_id=uuid.uuid4())
    owner = begin_chart(request, "testmod", "single")
    assert owner.visitor is not None
    assert owner.user is None
    assert Visitor.objects.filter(pk=request.visitor_id).exists()


# --- Access --------------------------------------------------------------------


@pytest.fixture
def own_chart(fake_module, client):
    vid = uuid.uuid4()
    client.cookies[COOKIE] = signed_visitor_cookie(vid)
    request, owner = anon(vid)
    return _chart(request, owner, title="Ayşe'nin haritası")


def test_owner_sees_chart_and_view_is_logged_once(client, own_chart):
    response = client.get(own_chart.get_absolute_url())
    assert response.status_code == 200
    assert "Ayşe&#x27;nin haritası" in response.content.decode()
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert "private" in response["Cache-Control"]
    own_chart.refresh_from_db()
    assert own_chart.view_count == 1
    assert ActivityLog.objects.filter(event=EventType.CHART_VIEWED, chart=own_chart).count() == 1
    assert not ActivityLog.objects.filter(
        event=EventType.PAGE_VIEW, path=own_chart.get_absolute_url()
    ).exists()


def test_other_browser_gets_404_until_shared(own_chart):
    from django.test import Client

    from cosmocritica.core.testing import BROWSER_UA

    stranger = Client(headers={"user-agent": BROWSER_UA})
    assert stranger.get(own_chart.get_absolute_url()).status_code == 404
    own_chart.visibility = Visibility.LINK
    own_chart.save()
    assert stranger.get(own_chart.get_absolute_url()).status_code == 200
    # …but sharing never grants delete/share rights.
    assert stranger.post(f"{own_chart.get_absolute_url()}sil/").status_code == 404


def test_share_toggle_and_delete(client, own_chart):
    url = own_chart.get_absolute_url()
    response = client.post(f"{url}paylas/", {"visibility": "link"}, headers={"accept": "application/json"})
    assert response.json() == {"ok": True, "visibility": "link", "url": url}
    assert ActivityLog.objects.filter(event=EventType.CHART_SHARED).count() == 1
    assert client.post(f"{url}paylas/", {"visibility": "everyone"}).status_code == 400

    assert client.get(f"{url}sil/").status_code == 200
    response = client.post(f"{url}sil/")
    assert response.status_code == 302
    own_chart.refresh_from_db()
    assert own_chart.deleted_at is not None
    assert ActivityLog.objects.filter(event=EventType.CHART_DELETED, chart=own_chart).exists()
    assert client.get(url).status_code == 404  # deleted charts vanish, even when shared


def test_disabled_module_hides_charts(client, own_chart):
    from cosmocritica.core.models import ModuleSetting

    ModuleSetting.objects.create(slug="testmod", enabled=False)
    assert client.get(own_chart.get_absolute_url()).status_code == 404


def test_staff_can_open_any_chart(own_chart):
    from django.test import Client

    from cosmocritica.core.testing import BROWSER_UA

    owner = User.objects.create_superuser("sahip@example.com", "x" * 12)
    staff = Client(headers={"user-agent": BROWSER_UA})
    staff.force_login(owner)
    assert staff.get(own_chart.get_absolute_url()).status_code == 200


def test_owned_by_scopes_lists(own_chart):
    vid = own_chart.visitor_id
    assert list(Chart.objects.owned_by(make_request(visitor_id=vid))) == [own_chart]
    assert list(Chart.objects.owned_by(make_request(visitor_id=uuid.uuid4()))) == []
    assert list(Chart.objects.owned_by(make_request())) == []


def test_deleting_account_removes_people_and_charts_but_keeps_logs(fake_module):
    from django.db.models import RestrictedError

    user = User.objects.create_user("ayse@example.com", "x" * 12)
    request = make_request(user=user, visitor_id=uuid.uuid4())
    owner = Owner.from_request(request)
    chart = _chart(request, owner, n=3, kind="group")
    person = chart.people.first()
    with pytest.raises(RestrictedError):
        person.delete()  # still a member of a chart
    log = ActivityLog.objects.get(event=EventType.CHART_CREATED)
    user.delete()
    assert not Person.objects.exists()
    assert not Chart.objects.exists()
    log.refresh_from_db()
    assert log.user is None
    assert log.chart is None
    assert Visitor.objects.get(pk=request.visitor_id).user is None
