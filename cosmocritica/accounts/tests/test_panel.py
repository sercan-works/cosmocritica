"""The user panel: lists, person edits (with recomputation), export, account deletion, MFA gate."""

from __future__ import annotations

import json
from datetime import time

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.conf import settings
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.charts.models import Chart, Person, Visibility
from cosmocritica.core.testing import person_fields
from cosmocritica.legal.models import ConsentRecord, DocumentKind
from cosmocritica.modules.humandesign import labels as L
from cosmocritica.modules.humandesign import services as hd
from cosmocritica.modules.humandesign.models import PersonDesign
from cosmocritica.modules.humandesign.tests.test_flows import FAMILY, group_post, personal_post

pytestmark = pytest.mark.django_db

PASSWORD = "Kozmik-Harita-2026!"
PANEL_URLS = ("panel", "charts", "people", "settings", "data", "delete")


@pytest.fixture
def user():
    return User.objects.create_user("ayse@example.com", PASSWORD)


@pytest.fixture
def member(client, user):
    """A signed-in browser (logged in through the real view, so claims and logs run)."""
    response = client.post(reverse("account_login"), {"login": user.email, "password": PASSWORD})
    assert response.status_code == 302
    return client


def make_personal(client, city, **overrides) -> Chart:
    response = client.post(reverse("humandesign:personal-create"), personal_post(city, **overrides))
    assert response.status_code == 302, response.content.decode()[:400]
    return Chart.objects.get(public_id=response["Location"].rstrip("/").rsplit("/", 1)[-1])


def make_penta(client, city) -> Chart:
    response = client.post(reverse("humandesign:penta-create"), group_post(city, FAMILY))
    assert response.status_code == 302, response.content.decode()[:400]
    return Chart.objects.get(public_id=response["Location"].rstrip("/").rsplit("/", 1)[-1])


def edit_post(person: Person, **overrides) -> dict:
    data = {
        "name": person.name,
        "birth_date": person.birth_date.isoformat(),
        "time_accuracy": person.time_accuracy,
        "birth_time": person.birth_time.strftime("%H:%M") if person.birth_time else "",
        "time_window": "60",
        "place": person.place_label,
        "city_id": str(person.city_id or ""),
        "gender": person.gender,
    }
    if person.is_self:
        data["is_self"] = "on"
    data.update(overrides)
    return {k: v for k, v in data.items() if v is not None}


# --- access ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", PANEL_URLS)
def test_panel_pages_require_login(client, name):
    response = client.get(reverse(f"accounts:{name}"))
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_login"))


@pytest.mark.parametrize("name", PANEL_URLS)
def test_panel_pages_render(member, name):
    response = member.get(reverse(f"accounts:{name}"))
    assert response.status_code == 200
    html = response.content.decode()
    assert 'aria-current="page"' in html
    assert '<meta name="robots" content="noindex, nofollow">' in html


def test_lists_show_only_own_rows(member, cities, user):
    mine = make_personal(member, cities["izmir"])
    other = User.objects.create_user("baska@example.com", PASSWORD)
    visitor = Visitor.objects.create()
    theirs_person = Person.objects.create(**person_fields(owner=other, visitor=visitor, name="Başkası"))
    theirs = Chart.objects.create(module="humandesign", kind="personal", title="Başkası", owner=other)
    theirs.members.create(person=theirs_person)

    charts_html = member.get(reverse("accounts:charts")).content.decode()
    assert mine.title in charts_html
    assert str(mine.public_id) in charts_html
    assert str(theirs.public_id) not in charts_html
    people_html = member.get(reverse("accounts:people")).content.decode()
    assert "Ayşe" in people_html
    assert "Başkası" not in people_html
    other_edit = reverse("accounts:person-edit", args=[theirs_person.public_id])
    assert member.get(other_edit).status_code == 404
    assert member.post(reverse("accounts:person-delete", args=[theirs_person.public_id])).status_code == 404


def test_overview_counts_and_recent_charts(member, cities):
    chart = make_personal(member, cities["izmir"])
    html = member.get(reverse("accounts:panel")).content.decode()
    assert chart.get_absolute_url() in html
    assert "Kişisel harita" in html
    assert "E-posta adresinizi henüz doğrulamadınız" in html


def test_chart_kind_filter(member, cities):
    personal = make_personal(member, cities["izmir"])
    penta = make_penta(member, cities["izmir"])
    url = reverse("accounts:charts")
    html = member.get(url, {"tur": "humandesign.penta"}).content.decode()
    assert str(penta.public_id) in html
    assert str(personal.public_id) not in html
    html = member.get(url, {"tur": "nope.nope"}).content.decode()  # unknown filter → everything
    assert str(penta.public_id) in html
    assert str(personal.public_id) in html


def test_people_list_shows_module_summary(member, cities):
    make_personal(member, cities["izmir"])
    design = PersonDesign.objects.get()
    html = member.get(reverse("accounts:people")).content.decode()
    assert str(L.TYPES[design.hd_type]) in html
    assert design.profile in html


def test_person_summaries_take_one_query(member, cities, django_assert_num_queries):
    make_penta(member, cities["izmir"])
    people = list(Person.objects.all())
    with django_assert_num_queries(1):
        summaries = hd.person_summaries(people)
    assert set(summaries) == {p.pk for p in people}


def test_share_toggle_from_panel_returns_to_the_list(member, cities):
    chart = make_personal(member, cities["izmir"])
    url = reverse("accounts:charts")
    response = member.post(
        reverse("charts:share", args=[chart.public_id]), {"visibility": "link", "next": url}
    )
    assert response["Location"] == url
    chart.refresh_from_db()
    assert chart.visibility == Visibility.LINK
    assert "Paylaşılıyor" in member.get(url).content.decode()
    response = member.post(
        reverse("charts:share", args=[chart.public_id]),
        {"visibility": "private", "next": "https://evil.example/"},
    )
    assert response["Location"] == chart.get_absolute_url()


# --- editing people ----------------------------------------------------------------------


def test_edit_form_is_prefilled(member, cities):
    make_personal(member, cities["izmir"])
    person = Person.objects.get()
    html = member.get(reverse("accounts:person-edit", args=[person.public_id])).content.decode()
    assert 'value="Ayşe"' in html
    assert 'value="1985-06-15"' in html
    assert 'value="14:30"' in html
    assert f'value="{cities["izmir"].pk}"' in html
    assert "data-chart-form" in html
    assert "1 harita yeniden hesaplanır" in html


def test_edit_birth_time_recomputes_person_and_every_chart(member, cities):
    personal = make_personal(member, cities["izmir"])
    penta = make_penta(member, cities["izmir"])  # Ayşe again: reused, not duplicated
    person = Person.objects.get(name="Ayşe")
    assert person.charts.count() == 2
    before_design = PersonDesign.objects.get(person=person).input_hash
    before_penta = penta.input_hash

    response = member.post(
        reverse("accounts:person-edit", args=[person.public_id]), edit_post(person, birth_time="06:05")
    )
    assert response.status_code == 302
    assert response["Location"] == reverse("accounts:people")

    person.refresh_from_db()
    assert person.birth_time == time(6, 5)
    design = PersonDesign.objects.get(person=person)
    assert design.input_hash != before_design
    assert design.input_hash == hd.expected_hash(person)
    personal.refresh_from_db()
    penta.refresh_from_db()
    assert personal.input_hash == design.input_hash
    assert penta.input_hash != before_penta
    log = ActivityLog.objects.get(event=EventType.PERSON_UPDATED)
    assert log.person == person
    assert log.metadata == {"fields": ["birth_time"], "moment_changed": True, "modules": ["humandesign"]}
    assert "06:05" not in json.dumps(log.metadata)  # values are never logged
    assert "yeniden hesaplandı" in member.get(reverse("accounts:people")).content.decode()


def test_renaming_renames_the_personal_chart_only(member, cities):
    personal = make_personal(member, cities["izmir"])
    penta = make_penta(member, cities["izmir"])
    person = Person.objects.get(name="Ayşe")
    member.post(reverse("accounts:person-edit", args=[person.public_id]), edit_post(person, name="Ayşe Nur"))
    personal.refresh_from_db()
    penta.refresh_from_db()
    assert personal.title == "Ayşe Nur"
    assert penta.title == "Ayşe, Mehmet, Deniz"
    log = ActivityLog.objects.get(event=EventType.PERSON_UPDATED)
    assert log.metadata["fields"] == ["name"]
    assert log.metadata["moment_changed"] is False


def test_saving_unchanged_data_changes_nothing(member, cities):
    make_personal(member, cities["izmir"])
    person = Person.objects.get()
    response = member.post(reverse("accounts:person-edit", args=[person.public_id]), edit_post(person))
    assert response.status_code == 302
    assert not ActivityLog.objects.filter(event=EventType.PERSON_UPDATED).exists()
    assert "Değişiklik yok" in member.get(response["Location"]).content.decode()


def test_edit_keeps_an_earlier_dst_answer(member, cities):
    make_personal(member, cities["istanbul"], birth_date="2015-11-08", birth_time="03:30", fold="1")
    person = Person.objects.get()
    url = reverse("accounts:person-edit", args=[person.public_id])
    html = member.get(url).content.decode()
    assert 'type="hidden" name="fold" value="1"' in html
    response = member.post(url, edit_post(person, fold="1"))
    assert response.status_code == 302
    assert not ActivityLog.objects.filter(event=EventType.PERSON_UPDATED).exists()


def test_invalid_edit_is_422_and_keeps_data(member, cities):
    make_personal(member, cities["izmir"])
    person = Person.objects.get()
    response = member.post(
        reverse("accounts:person-edit", args=[person.public_id]), edit_post(person, birth_date="1700-01-01")
    )
    assert response.status_code == 422
    assert "01.04.1850" in response.content.decode()
    person.refresh_from_db()
    assert person.birth_date.year == 1985


def test_delete_person_deletes_their_charts(member, cities):
    personal = make_personal(member, cities["izmir"])
    penta = make_penta(member, cities["izmir"])
    person = Person.objects.get(name="Ayşe")
    url = reverse("accounts:person-delete", args=[person.public_id])
    html = member.get(url).content.decode()
    assert personal.title in html
    assert penta.title in html
    assert member.post(url).status_code == 302
    person.refresh_from_db()
    personal.refresh_from_db()
    penta.refresh_from_db()
    assert person.deleted_at
    assert personal.deleted_at
    assert penta.deleted_at
    assert Person.objects.alive().count() == 2  # the rest of the family stays
    assert ActivityLog.objects.get(event=EventType.PERSON_DELETED).metadata == {"charts": 2}
    assert ActivityLog.objects.filter(event=EventType.CHART_DELETED).count() == 2


# --- settings, export ---------------------------------------------------------------------


def test_marketing_opt_in_is_recorded_as_consent(member, user):
    call_command("seed_legal", verbosity=0)
    url = reverse("accounts:settings")
    member.post(url, {"display_name": "Ayşe", "marketing_opt_in": "on"})
    member.post(url, {"display_name": "Ayşe"})
    user.refresh_from_db()
    assert user.display_name == "Ayşe"
    assert not user.marketing_opt_in
    records = ConsentRecord.objects.filter(user=user, kind=DocumentKind.MARKETING_CONSENT).order_by(
        "created_at"
    )
    assert [r.granted for r in records] == [True, False]
    changes = ActivityLog.objects.filter(event=EventType.SETTINGS_CHANGED).order_by("created_at")
    assert [log.metadata["fields"] for log in changes] == [
        ["display_name", "marketing_opt_in"],
        ["marketing_opt_in"],
    ]


def test_export_contains_people_charts_and_module_data(member, cities, user):
    chart = make_personal(member, cities["izmir"])
    response = member.post(reverse("accounts:data"))
    assert response.status_code == 200
    assert response["Content-Disposition"].startswith('attachment; filename="cosmocritica-verilerim-')
    assert response["Cache-Control"] == "no-store"
    data = json.loads(response.content)
    assert data["format"] == "cosmocritica-export/1"
    assert data["account"]["email"] == user.email
    [person] = data["people"]
    assert person["name"] == "Ayşe"
    assert person["birth_time"] == "14:30:00"
    assert person["modules"]["humandesign"]["type"] == PersonDesign.objects.get().hd_type
    assert [c["id"] for c in data["charts"]] == [str(chart.public_id)]
    assert {row["event"] for row in data["activity"]} >= {"login", "chart_created"}
    assert ActivityLog.objects.filter(event=EventType.DATA_EXPORTED, user=user).exists()


def test_export_get_does_not_download(member):
    response = member.get(reverse("accounts:data"))
    assert response["Content-Type"].startswith("text/html")
    assert not ActivityLog.objects.filter(event=EventType.DATA_EXPORTED).exists()


@override_settings(COSMO_RATE_LIMITS={"account.export": ("1/h",)})
def test_export_is_rate_limited(member):
    assert member.post(reverse("accounts:data")).status_code == 200
    assert member.post(reverse("accounts:data")).status_code == 429


# --- account deletion ------------------------------------------------------------------


def test_delete_account_needs_the_password(member, user):
    response = member.post(reverse("accounts:delete"), {"password": "yanlis-sifre", "confirm": "on"})
    assert response.status_code == 422
    assert "Şifre doğru değil" in response.content.decode()
    assert User.objects.filter(pk=user.pk).exists()
    response = member.post(reverse("accounts:delete"), {"password": PASSWORD})
    assert response.status_code == 422
    assert User.objects.filter(pk=user.pk).exists()


def test_delete_account_erases_data_and_anonymises_logs(member, cities, user):
    make_personal(member, cities["izmir"])
    make_penta(member, cities["izmir"])
    ActivityLog.objects.create(event=EventType.LOGIN_FAILED, metadata={"email": user.email})
    user_pk = user.pk

    response = member.post(reverse("accounts:delete"), {"password": PASSWORD, "confirm": "on"})
    assert response.status_code == 302
    assert response["Location"] == reverse("core:home")

    assert not User.objects.filter(pk=user_pk).exists()
    assert not Person.objects.exists()
    assert not Chart.objects.exists()
    assert not PersonDesign.objects.exists()
    logs = ActivityLog.objects.all()
    assert logs.exists()
    assert not logs.filter(user__isnull=False).exists()
    deleted = logs.get(event=EventType.ACCOUNT_DELETED)
    assert deleted.metadata == {"people": 3, "charts": 2}
    dump = json.dumps(list(logs.values_list("metadata", flat=True)), ensure_ascii=False)
    for secret in ("Ayşe", "Mehmet", user.email):
        assert secret not in dump
    assert not Visitor.objects.filter(user_id=user_pk).exists()
    assert member.get(reverse("accounts:panel")).status_code == 302  # signed out


# --- signing in and out ------------------------------------------------------------------


def test_chart_link_is_404_after_logout(member, cities):
    chart = make_personal(member, cities["izmir"])
    assert member.get(chart.get_absolute_url()).status_code == 200
    member.post(reverse("account_logout"))
    assert member.get(chart.get_absolute_url()).status_code == 404


def test_signup_records_terms_acceptance(client):
    call_command("seed_legal", verbosity=0)
    response = client.post(
        reverse("account_signup"), {"email": "yeni@example.com", "password1": PASSWORD, "password2": PASSWORD}
    )
    assert response.status_code == 302
    user = User.objects.get(email="yeni@example.com")
    assert ConsentRecord.objects.filter(user=user, kind=DocumentKind.TERMS, granted=True).exists()


@pytest.mark.parametrize("name", ["account_login", "account_signup", "account_reset_password"])
def test_entrance_pages_use_the_site_shell(client, name):
    response = client.get(reverse(name))
    assert response.status_code == 200
    html = response.content.decode()
    assert "auth-card" in html
    assert '<meta name="robots" content="noindex, nofollow">' in html
    assert "btn btn-primary" in html


def test_login_page_tells_about_moving_anonymous_charts(client, cities):
    make_personal(client, cities["izmir"])
    html = client.get(reverse("account_login")).content.decode()
    assert "1 harita, giriş yaptığınızda" in html


@pytest.mark.parametrize("name", ["account_email", "account_change_password", "mfa_index"])
def test_account_pages_sit_in_the_panel(member, name):
    response = member.get(reverse(name))
    assert response.status_code == 200
    html = response.content.decode()
    assert "panel-nav" in html
    assert f'href="{reverse(name)}" aria-current="page"' in html


def test_admin_login_goes_through_allauth(client):
    response = client.get("/" + settings.ADMIN_URL_PREFIX + "login/")
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_login"))


@override_settings(COSMO_REQUIRE_STAFF_MFA=True)
def test_staff_must_enable_mfa_before_admin(client):
    staff = User.objects.create_superuser("sahip@example.com", PASSWORD)
    client.force_login(staff)
    admin_url = "/" + settings.ADMIN_URL_PREFIX
    response = client.get(admin_url)
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_email"))  # 1. verify the address
    EmailAddress.objects.create(user=staff, email=staff.email, verified=True, primary=True)
    response = client.get(admin_url)
    assert response["Location"].startswith(reverse("mfa_activate_totp"))  # 2. add an authenticator
    Authenticator.objects.create(user=staff, type=Authenticator.Type.TOTP, data={"secret": "x"})
    assert client.get(admin_url).status_code == 200


@override_settings(COSMO_REQUIRE_STAFF_MFA=True)
def test_mfa_gate_ignores_members_and_public_pages(member):
    assert member.get(reverse("accounts:panel")).status_code == 200
    assert member.get("/" + settings.ADMIN_URL_PREFIX).status_code == 302  # not staff: admin login


def test_verification_email_is_turkish_and_names_the_site(client, mailoutbox):
    client.post(
        reverse("account_signup"), {"email": "yeni@example.com", "password1": PASSWORD, "password2": PASSWORD}
    )
    [message] = mailoutbox
    assert message.to == ["yeni@example.com"]
    assert message.subject == "[Cosmo Critica] Lütfen E-posta Adresinizi Onaylayın"
