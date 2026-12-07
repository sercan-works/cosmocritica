"""Human Design chart flows: forms → services → chart pages (uses the real ephemeris)."""

from __future__ import annotations

import io
import re
from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse

from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart, LocalTimeStatus, Person, Role, TimeAccuracy
from cosmocritica.core.antibot import antibot_data
from cosmocritica.core.registry import registry
from cosmocritica.core.testing import BROWSER_UA
from cosmocritica.geo.models import City, Country
from cosmocritica.geo.normalize import tr_fold
from cosmocritica.legal.models import ConsentRecord, DocumentKind
from cosmocritica.modules.humandesign import services
from cosmocritica.modules.humandesign.models import DesignRevision, PersonDesign

PERSONAL = reverse("humandesign:personal-create")
COMPOSITE = reverse("humandesign:composite-create")
PENTA = reverse("humandesign:penta-create")
JSON = {"accept": "application/json"}


@pytest.fixture
def cities(db):
    tr = Country.objects.create(code="TR", name="Turkey", name_tr="Türkiye")

    def city(pk, name, lat, lon, population):
        return City.objects.create(
            geonameid=pk,
            name=name,
            display_name=f"{name}, Türkiye",
            search_key=tr_fold(name),
            country=tr,
            latitude=lat,
            longitude=lon,
            timezone="Europe/Istanbul",
            population=population,
        )

    return {
        "izmir": city(311046, "İzmir", "38.412720", "27.138380", 2_500_000),
        "istanbul": city(745044, "İstanbul", "41.013840", "28.949660", 15_000_000),
    }


def person_fields(city, prefix: str = "", **overrides) -> dict:
    data = {
        "name": "Ayşe",
        "birth_date": "1985-06-15",
        "time_accuracy": "exact",
        "birth_time": "14:30",
        "place": city.display_name,
        "city_id": str(city.pk),
        "time_window": "60",
    }
    data.update(overrides)
    return {(f"{prefix}-{k}" if prefix else k): v for k, v in data.items()}


def personal_post(city, **overrides) -> dict:
    return {**person_fields(city, **overrides), **antibot_data()}


def group_post(city, people: list[dict], *, ack: bool = True) -> dict:
    data = {
        "members-TOTAL_FORMS": str(len(people)),
        "members-INITIAL_FORMS": "0",
        "members-MIN_NUM_FORMS": "0",
        "members-MAX_NUM_FORMS": "1000",
        **antibot_data(),
    }
    if ack:
        data["third_party_ack"] = "on"
    for i, overrides in enumerate(people):
        data.update(person_fields(city, prefix=f"members-{i}", **overrides))
    return data


FAMILY = [
    {"name": "Ayşe", "role": Role.MOTHER},
    {"name": "Mehmet", "birth_date": "1982-02-03", "birth_time": "08:10", "role": Role.FATHER},
    {"name": "Deniz", "birth_date": "2012-09-21", "birth_time": "23:45", "role": Role.CHILD},
]


def kb_links(html: str) -> set[str]:
    return {href.split("#")[0] for href in re.findall(r'href="(/human-design/bilgi-bankasi/[^"]+)"', html)}


# --- module wiring -------------------------------------------------------------------


def test_module_registers_three_chart_kinds(client, db):
    descriptor = registry.get("humandesign")
    assert [k.key for k in descriptor.chart_kinds] == ["personal", "composite", "penta"]
    assert (descriptor.kind("composite").min_people, descriptor.kind("composite").max_people) == (2, 2)
    assert (descriptor.kind("penta").min_people, descriptor.kind("penta").max_people) == (3, 5)
    html = client.get(reverse("charts:new")).content.decode()
    for url in (PERSONAL, COMPOSITE, PENTA):
        assert f'href="{url}"' in html


@pytest.mark.parametrize("url", [PERSONAL, COMPOSITE, PENTA, reverse("humandesign:index")])
def test_pages_render(client, db, url):
    response = client.get(url)
    assert response.status_code == 200
    assert "data-chart-form" in response.content.decode() or url == reverse("humandesign:index")


# --- personal ------------------------------------------------------------------------


def test_personal_post_redirects_to_chart_page(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"], is_self="on"))
    assert response.status_code == 302
    chart = Chart.objects.get()
    assert response["Location"] == chart.get_absolute_url()
    assert (chart.module, chart.kind, chart.title) == ("humandesign", "personal", "Ayşe")
    person = Person.objects.get()
    assert person.birth_utc == datetime(1985, 6, 15, 11, 30, tzinfo=UTC)  # İzmir was UTC+3 (summer time)
    assert person.place_label == "İzmir, Türkiye"
    assert person.is_self
    assert chart.members.get().role == Role.SELF
    design = PersonDesign.objects.get(person=person)
    assert design.engine_version
    assert design.input_hash == chart.input_hash
    assert design.time_certain
    assert design.uncertainty is None
    assert ActivityLog.objects.filter(event=EventType.CHART_CREATED, chart=chart).exists()

    page = client.get(response["Location"])
    assert page.status_code == 200
    html = page.content.decode()
    for key in ("type", "strategy", "authority", "profile", "definition", "cross", "signature", "not_self"):
        assert f'data-attr="{key}"' in html
    assert 'class="bodygraph' in html


def test_personal_json_envelope(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"]), headers=JSON)
    assert response.status_code == 201
    body = response.json()
    chart = Chart.objects.get()
    assert body["ok"] is True
    assert body["chart"] == {
        "id": str(chart.public_id),
        "url": chart.get_absolute_url(),
        "title": "Ayşe",
        "kind": "personal",
    }
    assert set(body["bodygraph"]) == {"gates", "centers", "channels"}
    assert body["bodygraph"]["gates"]
    assert body["bodygraph"]["centers"]
    assert "data-chart-summary" in body["html"]["summary"]
    assert "data-full-chart" in body["html"]["summary"]


def test_invalid_form_is_422_and_logs_field_names_only(client, cities):
    data = personal_post(cities["izmir"], place="", city_id="")
    response = client.post(PERSONAL, data)
    assert response.status_code == 422
    assert "data-chart-form" in response.content.decode()
    assert not Chart.objects.exists()
    log = ActivityLog.objects.get(event=EventType.FORM_INVALID)
    assert log.metadata["fields"] == ["place"]
    assert "Ayşe" not in str(log.metadata)


def test_invalid_json_returns_errors_and_form_html(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"], birth_date=""), headers=JSON)
    assert response.status_code == 422
    body = response.json()
    assert body["ok"] is False
    assert body["code"] == "invalid"
    assert "birth_date" in body["errors"]
    assert body["html"]["form"].lstrip().startswith("<form")


def test_place_is_resolved_on_the_server_without_javascript(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"], place="izmir", city_id=""))
    assert response.status_code == 302
    assert Person.objects.get().city == cities["izmir"]


def test_unknown_place_is_rejected(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"], place="Atlantis", city_id=""))
    assert response.status_code == 422
    assert "Bu yeri bulamadık" in response.content.decode()


def test_ambiguous_dst_hour_asks_which_one(client, cities):
    # Turkey's 2015 DST end was postponed to 8 November: 03:00–03:59 happened twice.
    data = personal_post(cities["istanbul"], birth_date="2015-11-08", birth_time="03:30")
    response = client.post(PERSONAL, data)
    assert response.status_code == 422
    html = response.content.decode()
    assert "iki kez yaşanmış" in html
    assert 'name="fold"' in html
    assert "UTC+03:00" in html
    assert "UTC+02:00" in html
    assert not Chart.objects.exists()

    response = client.post(PERSONAL, {**data, "fold": "1", **antibot_data()})
    assert response.status_code == 302
    person = Person.objects.get()
    assert person.fold == 1
    assert person.birth_utc == datetime(2015, 11, 8, 1, 30, tzinfo=UTC)  # second 03:30 = UTC+2
    assert person.local_time_status == LocalTimeStatus.AMBIGUOUS_RESOLVED


def test_nonexistent_dst_time_suggests_the_real_one(client, cities):
    response = client.post(
        PERSONAL, personal_post(cities["istanbul"], birth_date="2011-03-28", birth_time="03:30")
    )
    assert response.status_code == 422
    assert "04:30" in response.content.decode()


def test_unknown_birth_time_scans_the_whole_day(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"], time_accuracy="unknown", birth_time=""))
    assert response.status_code == 302
    person = Person.objects.get()
    assert person.time_accuracy == TimeAccuracy.UNKNOWN
    assert person.birth_time is None
    assert person.birth_utc == datetime(1985, 6, 15, 9, 0, tzinfo=UTC)  # local noon
    design = person.hd_design
    assert design.uncertainty["samples"] == 360
    # On this day the type flips between Generator and Manifesting Generator.
    type_values = {o["value"] for o in design.uncertainty["attributes"]["type"]}
    assert type_values == {"generator", "manifesting_generator"}
    assert design.time_certain is False
    html = client.get(response["Location"]).content.decode()
    assert "Doğum saatine göre değişenler" in html
    assert "bilinmiyor (öğlen 12:00 ile hesaplandı)" in html


def test_approximate_time_scans_its_window(client, cities):
    data = personal_post(cities["izmir"], time_accuracy="approx", time_window="30")
    assert client.post(PERSONAL, data).status_code == 302
    person = Person.objects.get()
    assert person.time_window_minutes == 30
    assert person.hd_design.uncertainty["samples"] == 16  # 60 minutes every 4 minutes, both ends


def test_manual_utc_offset(client, cities):
    assert client.post(PERSONAL, personal_post(cities["izmir"], utc_offset="+02:00")).status_code == 302
    person = Person.objects.get()
    assert person.local_time_status == LocalTimeStatus.MANUAL_OFFSET
    assert person.birth_utc == datetime(1985, 6, 15, 12, 30, tzinfo=UTC)


@pytest.mark.parametrize("value", ["abc", "+15:00"])
def test_bad_utc_offset_is_rejected(client, cities, value):
    assert client.post(PERSONAL, personal_post(cities["izmir"], utc_offset=value)).status_code == 422


def test_birth_date_outside_ephemeris_range_is_rejected(client, cities):
    response = client.post(PERSONAL, personal_post(cities["izmir"], birth_date="1801-01-01"))
    assert response.status_code == 422
    assert not Person.objects.exists()


def test_honeypot_submission_is_rejected(client, cities):
    data = {**personal_post(cities["izmir"]), "website": "http://spam.example"}
    assert client.post(PERSONAL, data).status_code == 422
    assert not Chart.objects.exists()
    assert ActivityLog.objects.get(event=EventType.FORM_INVALID).metadata["bot"] == "honeypot"


@override_settings(COSMO_RATE_LIMITS={"chart.create": ("1/h",)})
def test_rate_limit_answers_429_envelope(client, cities):
    assert client.post(PERSONAL, personal_post(cities["izmir"])).status_code == 302
    response = client.post(PERSONAL, personal_post(cities["izmir"], name="Ali"), headers=JSON)
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert Chart.objects.count() == 1
    # The denial is logged even though chart creation is transactional.
    assert ActivityLog.objects.filter(event=EventType.RATE_LIMITED).exists()


def test_same_birth_data_reuses_the_person(client, cities):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    client.post(PERSONAL, personal_post(cities["izmir"]))
    assert Chart.objects.count() == 2
    assert Person.objects.count() == 1
    assert PersonDesign.objects.count() == 1


# --- composite & penta ------------------------------------------------------------------


@pytest.fixture
def legal(db):
    call_command("seed_legal", verbosity=0)


def test_composite_requires_the_third_party_declaration(client, cities, legal):
    people = [{"name": "Ayşe"}, {"name": "Mehmet", "birth_date": "1982-02-03"}]
    response = client.post(COMPOSITE, group_post(cities["izmir"], people, ack=False))
    assert response.status_code == 422
    assert "beyanı onaylayın" in response.content.decode()
    assert not Chart.objects.exists()


def test_composite_creates_a_two_person_chart(client, cities, legal):
    people = [{"name": "Ayşe", "is_self": "on"}, {"name": "Mehmet", "birth_date": "1982-02-03"}]
    response = client.post(COMPOSITE, group_post(cities["izmir"], people))
    assert response.status_code == 302
    chart = Chart.objects.get()
    assert (chart.kind, chart.title) == ("composite", "Ayşe & Mehmet")
    assert [m.role for m in chart.members.order_by("order")] == [Role.SELF, Role.PARTNER]
    assert set(chart.result["counts"]) == {"electromagnetic", "companionship", "dominance", "compromise"}
    consent = ConsentRecord.objects.get()
    assert consent.document.kind == DocumentKind.THIRD_PARTY
    assert consent.metadata["chart"] == str(chart.public_id)
    page = client.get(response["Location"])
    assert page.status_code == 200
    assert "Bağlantı teması" in page.content.decode()


def test_penta_with_three_family_members(client, cities, legal):
    response = client.post(PENTA, group_post(cities["izmir"], FAMILY), headers=JSON)
    assert response.status_code == 201
    chart = Chart.objects.get()
    assert chart.kind == "penta"
    assert [m.role for m in chart.members.order_by("order")] == [Role.MOTHER, Role.FATHER, Role.CHILD]
    assert chart.title == "Ayşe, Mehmet, Deniz"
    assert len(chart.result["channels"]) == 6
    assert response.json()["bodygraph"]["centers"].keys() <= {"g", "throat", "sacral"}


def test_penta_skips_untouched_optional_blocks(client, cities, legal):
    data = group_post(cities["izmir"], FAMILY)
    data["members-TOTAL_FORMS"] = "5"
    # What the browser posts for the two hidden, empty blocks (their defaults, unchanged).
    for i, role in ((3, Role.CHILD), (4, Role.SIBLING)):
        data |= {
            f"members-{i}-time_accuracy": "exact",
            f"members-{i}-time_window": "60",
            f"members-{i}-role": role,
        }
    assert client.post(PENTA, data).status_code == 302
    assert Chart.objects.get().members.count() == 3


@pytest.mark.parametrize("count", [2, 6])
def test_penta_rejects_too_few_or_too_many(client, cities, legal, count):
    people = [{"name": f"Kişi {i}", "birth_date": f"19{70 + i}-01-0{1 + i % 9}"} for i in range(count)]
    response = client.post(PENTA, group_post(cities["izmir"], people))
    assert response.status_code == 422
    assert not Chart.objects.exists()


def test_same_person_twice_in_a_group_is_rejected(client, cities, legal):
    response = client.post(COMPOSITE, group_post(cities["izmir"], [{"name": "Ayşe"}, {"name": "ayşe "}]))
    assert response.status_code == 422
    assert "iki kez" in response.content.decode()


def test_saved_people_can_be_picked(client, cities, legal):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    ayse = Person.objects.get()
    page = client.get(PENTA).content.decode()
    assert str(ayse.public_id) in page
    people = [
        {"saved": str(ayse.public_id), "name": "", "place": "", "city_id": "", "birth_date": ""},
        *FAMILY[1:],
    ]
    people[0]["role"] = Role.MOTHER
    response = client.post(PENTA, group_post(cities["izmir"], people))
    assert response.status_code == 302
    assert Person.objects.count() == 3
    assert Chart.objects.get(kind="penta").members.filter(person=ayse).exists()


def test_other_browsers_people_cannot_be_picked(client, cities, legal):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    stranger = Client(headers={"user-agent": BROWSER_UA})
    people = [{"saved": str(Person.objects.get().public_id)}, {"name": "Mehmet", "birth_date": "1982-02-03"}]
    assert stranger.post(COMPOSITE, group_post(cities["izmir"], people)).status_code == 422


# --- chart pages & KB links ------------------------------------------------------------


def test_every_kb_link_on_chart_pages_resolves(client, cities, legal):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    client.post(
        COMPOSITE,
        group_post(cities["izmir"], [{"name": "Ayşe"}, {"name": "Mehmet", "birth_date": "1982-02-03"}]),
    )
    client.post(PENTA, group_post(cities["izmir"], FAMILY))
    links: set[str] = set()
    for chart in Chart.objects.all():
        html = client.get(chart.get_absolute_url()).content.decode()
        found = kb_links(html)
        assert found, chart.kind
        links |= found
    assert len(links) > 40
    broken = [url for url in sorted(links) if client.get(url).status_code != 200]
    assert broken == []


def test_stale_design_is_recomputed_on_view_and_revision_recorded(client, cities):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    chart = Chart.objects.get()
    design = PersonDesign.objects.get()
    real_type = design.hd_type
    PersonDesign.objects.filter(pk=design.pk).update(
        input_hash="old", hd_type="reflector", engine_version="0.9.0"
    )
    assert client.get(chart.get_absolute_url()).status_code == 200
    design.refresh_from_db()
    assert design.hd_type == real_type
    assert design.input_hash == services.expected_hash(design.person)
    revision = DesignRevision.objects.get()
    assert revision.changes["type"] == ["reflector", real_type]
    assert (revision.from_version, revision.reason) == ("0.9.0", "engine")
    assert ActivityLog.objects.filter(event=EventType.CHART_RECOMPUTED, chart=chart).exists()


def test_group_chart_recomputes_when_a_member_changes(client, cities, legal):
    client.post(PENTA, group_post(cities["izmir"], FAMILY))
    chart = Chart.objects.get()
    Chart.objects.filter(pk=chart.pk).update(result={}, input_hash="old")
    chart.refresh_from_db()
    assert services.refresh_chart(chart) is True
    assert len(chart.result["channels"]) == 6
    assert services.refresh_chart(chart) is False


def test_hd_recompute_command(client, cities):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    PersonDesign.objects.update(input_hash="old")
    out = io.StringIO()
    call_command("hd_recompute", "--dry-run", stdout=out)
    assert "Eskimiş tasarım: 1" in out.getvalue()
    call_command("hd_recompute", stdout=out)
    assert PersonDesign.objects.get().input_hash == services.expected_hash(Person.objects.get())


def test_export_person(client, cities):
    client.post(PERSONAL, personal_post(cities["izmir"]))
    person = Person.objects.get()
    exported = registry.get("humandesign").exporter(person)
    assert exported["type"] == person.hd_design.hd_type
    assert set(exported["activations"]) == {"personality", "design"}
