"""Transit view and synastry charts: forms → services → pages (uses the real ephemeris)."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from cosmocritica.charts.models import Chart, Person, Role
from cosmocritica.core.antibot import antibot_data
from cosmocritica.core.registry import registry
from cosmocritica.legal.models import ConsentRecord, DocumentKind
from cosmocritica.modules.astrology import services
from cosmocritica.modules.astrology.models import PersonNatal

NATAL = reverse("astrology:natal-create")
TRANSIT = reverse("astrology:transit-create")
SYNASTRY = reverse("astrology:synastry-create")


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


def single_post(city, **overrides) -> dict:
    return {**person_fields(city, **overrides), **antibot_data()}


def pair_post(city, people: list[dict], *, ack: bool = True) -> dict:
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


COUPLE = [
    {"name": "Ayşe", "is_self": "on"},
    {"name": "Mehmet", "birth_date": "1982-02-03", "birth_time": "08:10"},
]


@pytest.fixture
def legal(db):
    call_command("seed_legal", verbosity=0)


def test_module_registers_three_kinds(client, db):
    descriptor = registry.get("astrology")
    assert [k.key for k in descriptor.chart_kinds] == ["natal", "transit", "synastry"]
    synastry = descriptor.kind("synastry")
    assert (synastry.min_people, synastry.max_people) == (2, 2)
    html = client.get(reverse("charts:new")).content.decode()
    for url in (NATAL, TRANSIT, SYNASTRY):
        assert f'href="{url}"' in html


@pytest.mark.parametrize("url", [TRANSIT, SYNASTRY])
def test_forms_render(client, db, url):
    response = client.get(url)
    assert response.status_code == 200
    assert "data-chart-form" in response.content.decode()


# --- transits --------------------------------------------------------------------------


def test_transit_entry_creates_a_natal_chart_and_opens_its_calendar(client, cities):
    response = client.post(TRANSIT, single_post(cities["izmir"]))
    assert response.status_code == 302
    chart = Chart.objects.get()
    assert (chart.module, chart.kind) == ("astrology", "natal")
    assert response["Location"] == chart.get_absolute_url() + "?takvim="
    assert "data-calendar-grid" in client.get(response["Location"]).content.decode()

    page = client.get(chart.get_absolute_url() + "?transit=")
    assert page.status_code == 200
    html = page.content.decode()
    assert "wheel--bi" in html
    assert html.count('class="wh-body wh-body--outer"') == 14
    assert html.count('class="wh-body wh-body--inner"') == 14
    assert "data-timeline" in html
    assert "data-transit-bodies" in html
    assert 'aria-current="page"' in html


def test_transit_entry_reuses_the_owners_natal_chart(client, cities):
    client.post(NATAL, single_post(cities["izmir"]))
    response = client.post(TRANSIT, single_post(cities["izmir"]))
    assert Chart.objects.count() == 1
    assert response["Location"] == Chart.objects.get().get_absolute_url() + "?takvim="


def test_transit_entry_for_a_saved_person(client, cities):
    client.post(NATAL, single_post(cities["izmir"]))
    person = Person.objects.get()
    data = single_post(
        cities["izmir"], saved=str(person.public_id), name="", place="", city_id="", birth_date=""
    )
    response = client.post(TRANSIT, data)
    assert response.status_code == 302
    assert Chart.objects.count() == 1


def test_transit_view_for_a_chosen_day(client, cities):
    client.post(NATAL, single_post(cities["izmir"]))
    chart = Chart.objects.get()
    html = client.get(chart.get_absolute_url() + "?transit=2030-05-01").content.decode()
    assert 'value="2030-05-01"' in html
    assert "1 Mayıs 2030 12:00" in html
    assert "Bugüne dön" in html


@pytest.mark.parametrize("value", ["yarın", "1700-01-01", "2030-13-40"])
def test_bad_transit_day_falls_back_to_now(client, cities, value):
    client.post(NATAL, single_post(cities["izmir"]))
    chart = Chart.objects.get()
    response = client.get(chart.get_absolute_url(), {"transit": value})
    assert response.status_code == 200
    assert "bugünkü transitler gösteriliyor" in response.content.decode()


def test_transit_moment_is_now_for_today_and_noon_otherwise():
    now = services.transit_moment(None)
    assert abs((timezone.now() - now).total_seconds()) < 61
    assert services.transit_moment(timezone.localdate()).second == 0
    noon = services.transit_moment(date(2030, 5, 1))
    assert timezone.localtime(noon).hour == 12
    assert services.parse_transit_day("2030-05-01") == date(2030, 5, 1)
    assert services.parse_transit_day("2150-01-01") is None


def test_natal_page_links_to_transits(client, cities):
    client.post(NATAL, single_post(cities["izmir"]))
    chart = Chart.objects.get()
    html = client.get(chart.get_absolute_url()).content.decode()
    assert f'href="{chart.get_absolute_url()}?transit="' in html


def test_transits_without_birth_time(client, cities):
    client.post(TRANSIT, single_post(cities["izmir"], time_accuracy="unknown", birth_time=""))
    chart = Chart.objects.get()
    html = client.get(chart.get_absolute_url() + "?transit=").content.decode()
    assert "Doğum haritanızdaki ev" not in html
    assert 'class="wh-cusp"' not in html


# --- synastry --------------------------------------------------------------------------


def test_synastry_requires_the_third_party_declaration(client, cities, legal):
    response = client.post(SYNASTRY, pair_post(cities["izmir"], COUPLE, ack=False))
    assert response.status_code == 422
    assert "beyanı onaylayın" in response.content.decode()
    assert not Chart.objects.exists()


def test_synastry_creates_a_two_person_chart(client, cities, legal):
    response = client.post(SYNASTRY, pair_post(cities["izmir"], COUPLE))
    assert response.status_code == 302
    chart = Chart.objects.get()
    assert (chart.module, chart.kind, chart.title) == ("astrology", "synastry", "Ayşe & Mehmet")
    assert [m.role for m in chart.members.order_by("order")] == [Role.SELF, Role.PARTNER]
    natals = [PersonNatal.objects.get(person=m.person) for m in chart.members.order_by("order")]
    assert chart.input_hash == services.synastry_hash(natals)
    assert chart.result["aspects"]
    assert set(chart.result["tones"]) == {"soft", "hard", "blend"}
    consent = ConsentRecord.objects.get()
    assert consent.document.kind == DocumentKind.THIRD_PARTY
    assert consent.metadata == {"chart": str(chart.public_id), "kind": "astrology.synastry", "people": 2}

    # The chart opens on the plain-language reading; the wheel and the tables are technical.
    html = client.get(response["Location"]).content.decode()
    assert "data-synastry-reading" in html
    assert "wheel--bi" not in html
    html = client.get(response["Location"] + "?teknik").content.decode()
    assert "wheel--bi" in html
    assert "Aranızdaki açılar" in html
    assert html.count("data-overlay") == 2
    assert "Ayşe → Mehmet evleri" in html
    assert 'aria-current="page"' in html


def test_same_person_twice_is_rejected(client, cities, legal):
    response = client.post(SYNASTRY, pair_post(cities["izmir"], [{"name": "Ayşe"}, {"name": "Ayşe"}]))
    assert response.status_code == 422
    assert "Aynı kişi iki kez" in response.content.decode()


def test_synastry_without_a_birth_time_has_no_overlay_for_that_host(client, cities, legal):
    people = [COUPLE[0], {**COUPLE[1], "time_accuracy": "unknown", "birth_time": ""}]
    client.post(SYNASTRY, pair_post(cities["izmir"], people))
    chart = Chart.objects.get()
    assert chart.result["overlays"]["a_in_b"] is None
    html = client.get(chart.get_absolute_url() + "?teknik").content.decode()
    assert "Mehmet için doğum saati bilinmediğinden" in html
    html = client.get(chart.get_absolute_url()).content.decode()
    assert "yükseleni okunamadı" in html


def test_synastry_recomputes_when_a_member_changes(client, cities, legal):
    client.post(SYNASTRY, pair_post(cities["izmir"], COUPLE))
    chart = Chart.objects.get()
    Chart.objects.filter(pk=chart.pk).update(result={}, input_hash="old")
    chart.refresh_from_db()
    assert services.refresh_chart(chart) is True
    assert chart.result["aspects"]
    assert services.refresh_chart(chart) is False

    mehmet = chart.members.order_by("order").last().person
    Person.objects.filter(pk=mehmet.pk).update(birth_utc=datetime.fromisoformat("1982-02-03T20:00:00+00:00"))
    assert services.refresh_chart(chart) is True


def test_synastry_groups_and_overlay_rows():
    from cosmocritica.modules.astrology import presenters

    def aspect(a, b, kind):
        return {"a": a, "b": b, "aspect": kind, "orb": 1.0, "out_of_sign": False, "major": True}

    groups = presenters.synastry_groups(
        [
            aspect("sun", "moon", "trine"),
            aspect("saturn", "mercury", "square"),
            aspect("chiron", "venus", "sextile"),
        ],
        ("Ayşe", "Mehmet"),
    )
    assert [r["key"] for r in groups["personal"]] == ["trine"]
    assert [r["key"] for r in groups["core"]] == ["square"]
    assert [r["key"] for r in groups["other"]] == ["sextile"]
    assert groups["personal"][0]["motion"] == ""
    assert groups["personal"][0]["tone"] == "soft"
    rows = presenters.overlay_rows({"sun": 7, "moon": 7, "asc": 1})
    assert [len(r["bodies"]) for r in rows] == [1, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0]
    assert presenters.overlay_rows(None) == []
