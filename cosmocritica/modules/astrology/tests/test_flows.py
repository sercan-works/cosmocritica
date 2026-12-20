"""Astrology flows: form → services → natal chart page (uses the real ephemeris)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from django.urls import reverse

from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart, Person, Role, TimeAccuracy
from cosmocritica.core.antibot import antibot_data
from cosmocritica.core.registry import registry
from cosmocritica.modules.astrology import presenters, services
from cosmocritica.modules.astrology.models import PersonNatal

NATAL = reverse("astrology:natal-create")


def natal_post(city, **overrides) -> dict:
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
    return {**data, **antibot_data()}


# --- module wiring -------------------------------------------------------------------


def test_module_registers_natal_kind(client, db):
    descriptor = registry.get("astrology")
    assert descriptor.kind("natal").create_url() == NATAL
    html = client.get(reverse("charts:new")).content.decode()
    assert f'href="{NATAL}"' in html


@pytest.mark.parametrize("url", [NATAL, reverse("astrology:index")])
def test_pages_render(client, db, url):
    assert client.get(url).status_code == 200


def test_urls_are_turkish():
    assert reverse("astrology:index") == "/astroloji/"
    assert NATAL == "/astroloji/dogum-haritasi/yeni/"


# --- natal chart ---------------------------------------------------------------------


def test_natal_post_redirects_to_chart_page(client, cities):
    response = client.post(NATAL, natal_post(cities["izmir"], is_self="on"))
    assert response.status_code == 302
    chart = Chart.objects.get()
    assert response["Location"] == chart.get_absolute_url()
    assert (chart.module, chart.kind, chart.title) == ("astrology", "natal", "Ayşe")
    person = Person.objects.get()
    assert person.birth_utc == datetime(1985, 6, 15, 11, 30, tzinfo=UTC)
    assert chart.members.get().role == Role.SELF
    natal = PersonNatal.objects.get(person=person)
    assert natal.input_hash == chart.input_hash == services.expected_hash(person)
    assert (natal.sun_sign, natal.house_system, natal.house_system_used) == ("gemini", "placidus", "placidus")
    assert natal.asc_sign
    assert natal.time_known
    assert natal.time_certain
    assert natal.uncertainty is None
    assert ActivityLog.objects.filter(event=EventType.CHART_CREATED, chart=chart).exists()

    page = client.get(response["Location"])
    assert page.status_code == 200
    html = page.content.decode()
    # The default view is the plain-language reading.
    for key in ("sun", "moon", "asc"):
        assert f'data-trio="{key}"' in html
    for key in ("ruler", "element", "modality"):
        assert f'data-fact="{key}"' in html
    assert 'class="wheel ' in html
    assert html.count('class="wh-body"') == 14
    assert html.count("data-placement=") == 14  # 10 planets, Chiron, Lilith, ASC, MC
    assert "data-nodes" in html
    # Node sign and house axes, then the money card.
    assert html.count('data-list="release"') == html.count('data-list="toward"') == 3
    assert "data-money" in html
    assert "Bolluğu büyüten adımlar" in html
    assert "Bırakmanız gerekenler" in html
    assert html.count('class="reading-card house-card"') == 12
    assert "data-aspect-card=" in html  # aspects read in plain words
    # Every interpretation card opens on click: 14 placements, the nodes, money, 12 houses, the aspects.
    assert html.count("data-card") == 28 + html.count("data-aspect-card=")  # … and the money card
    main = html.split('<main id="main"', 1)[1].split("</main>", 1)[0]  # the header has a menu <details>
    assert main.count("<details ") == main.count("data-card") + main.count("data-more")
    assert "Daha hafif açılar · " in html  # the wider aspects fold away
    assert "data-expand-all" in html
    assert "İkizler" in html  # Sun in Gemini
    assert "15.06.1985 · 14:30 · İzmir" in html
    assert "data-aspects" not in html  # the tables live on the technical view
    assert 'class="wh-aspect wh-aspect--' not in html  # and so do the wheel's aspect lines
    assert f'href="{chart.get_absolute_url()}?teknik"' in html

    technical = client.get(chart.get_absolute_url() + "?teknik").content.decode()
    for key in ("sun", "moon", "asc", "ruler", "element", "modality"):
        assert f'data-attr="{key}"' in technical
    assert "data-houses" in technical
    assert "data-aspects" in technical
    assert 'aria-current="page">Teknik ayrıntılar' in technical
    assert 'class="wh-aspect wh-aspect--' in technical


def test_invalid_form_is_422_and_logs_field_names_only(client, cities):
    response = client.post(NATAL, natal_post(cities["izmir"], place="", city_id=""))
    assert response.status_code == 422
    assert "data-chart-form" in response.content.decode()
    assert not Chart.objects.exists()
    log = ActivityLog.objects.get(event=EventType.FORM_INVALID)
    assert log.object_type == "astrology.natal"
    assert log.metadata["fields"] == ["place"]
    assert "Ayşe" not in str(log.metadata)


def test_unknown_birth_time_has_no_houses_and_scans_signs_only(client, cities):
    response = client.post(NATAL, natal_post(cities["izmir"], time_accuracy="unknown", birth_time=""))
    assert response.status_code == 302
    person = Person.objects.get()
    assert person.time_accuracy == TimeAccuracy.UNKNOWN
    natal = person.natal
    assert natal.time_known is False
    assert natal.asc_sign == ""
    assert natal.house_system_used == ""
    assert natal.result["houses"] is None
    assert natal.uncertainty["samples"] == 360
    assert all(key.startswith("sign:") for key in natal.uncertainty["attributes"])
    html = client.get(response["Location"]).content.decode()
    assert "data-house-list" not in html
    assert "data-money" not in html  # money is read from the houses
    assert 'id="yukselen"' not in html
    assert 'class="wh-cusp"' not in html
    assert "saat bilinmiyor" in html
    assert "Yükselen burcu bulmak için doğum saati gerekir." in html
    assert 'data-part="house"' not in html
    technical = client.get(response["Location"] + "?teknik").content.decode()
    assert "data-houses" not in technical
    assert "bilinmiyor (öğlen 12:00 ile hesaplandı)" in technical


def test_moon_changing_sign_during_an_unknown_day_is_shown(client, cities):
    # On 1985-06-16 the Moon entered Gemini at 07:00 UTC (10:00 in Turkey).
    client.post(
        NATAL, natal_post(cities["izmir"], birth_date="1985-06-16", time_accuracy="unknown", birth_time="")
    )
    natal = PersonNatal.objects.get()
    moon = {o["value"] for o in natal.uncertainty["attributes"]["sign:moon"]}
    assert moon == {"taurus", "gemini"}
    assert natal.time_certain is False
    url = Chart.objects.get().get_absolute_url()
    html = client.get(url).content.decode()
    assert "Doğum saatine göre değişebilir: İkizler %59 · Boğa %41" in html  # under the Moon
    technical = client.get(url + "?teknik").content.decode()
    assert "Doğum saatine göre değişenler" in technical
    assert "Ay burcu" in technical


def test_approximate_time_scans_rising_sign_and_houses(client, cities):
    client.post(NATAL, natal_post(cities["izmir"], time_accuracy="approx", time_window="60"))
    natal = PersonNatal.objects.get()
    assert natal.time_known is True
    assert natal.uncertainty["samples"] == 31  # 120 minutes every 4 minutes, both ends
    assert "asc_sign" in natal.uncertainty["attributes"]
    assert any(k.startswith("house:") for k in natal.uncertainty["attributes"])


def test_polar_birth_falls_back_to_porphyry(client, cities):
    city = cities["izmir"]
    city.latitude, city.longitude = "78.223200", "15.626700"  # Longyearbyen
    city.timezone = "Arctic/Longyearbyen"
    city.save()
    response = client.post(NATAL, natal_post(city, birth_date="1990-12-21", birth_time="12:00"))
    assert response.status_code == 302
    natal = PersonNatal.objects.get()
    assert (natal.house_system, natal.house_system_used) == ("placidus", "porphyry")
    html = client.get(response["Location"] + "?teknik").content.decode()
    assert "Porphyry kullanıldı" in html


# --- recomputation and hooks ---------------------------------------------------------


def test_stale_natal_is_recomputed_on_view(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    chart = Chart.objects.get()
    PersonNatal.objects.update(input_hash="old", sun_sign="aries")
    assert client.get(chart.get_absolute_url()).status_code == 200
    natal = PersonNatal.objects.get()
    assert natal.sun_sign == "gemini"
    assert natal.input_hash == services.expected_hash(natal.person)


def test_refresh_chart_updates_chart_hash(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    chart = Chart.objects.get()
    Chart.objects.filter(pk=chart.pk).update(input_hash="old")
    chart.refresh_from_db()
    assert services.refresh_chart(chart) is True
    assert chart.input_hash == PersonNatal.objects.get().input_hash
    assert services.refresh_chart(chart) is False


def test_refresh_person_recomputes_only_existing_natal(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    person = Person.objects.get()
    Person.objects.filter(pk=person.pk).update(birth_utc=datetime(1985, 6, 15, 23, 0, tzinfo=UTC))
    person.refresh_from_db()
    assert services.refresh_person(person) is True
    assert PersonNatal.objects.get().input_hash == services.expected_hash(person)

    other = Person.objects.create(
        **{
            f.name: getattr(person, f.name)
            for f in Person._meta.concrete_fields
            if f.name not in ("id", "public_id")
        }
    )
    assert services.refresh_person(other) is False
    assert not PersonNatal.objects.filter(person=other).exists()


def test_person_summaries_and_export(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    person = Person.objects.get()
    summary = registry.get("astrology").person_summarizer([person])[person.pk]
    assert summary.startswith("Güneş İkizler · Ay ")
    assert "Yükselen" in summary
    exported = registry.get("astrology").exporter(person)
    assert exported["bodies"]["sun"]["sign"] == "gemini"
    assert len(exported["house_cusps"]) == 12
    assert exported["house_system"] == "placidus"


def test_admin_hooks(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    descriptor = registry.get("astrology")
    panels = descriptor.dashboard_panels()
    assert panels[0]["items"][0]["label"] == "İkizler"
    preview = descriptor.person_previewer(Person.objects.get())
    assert 'class="wheel ' in preview


# --- presenters ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("degree", "text"), [(0.0, "0°00′"), (10.548, "10°32′"), (29.99999, "29°59′"), (15.5, "15°30′")]
)
def test_dms_truncates_minutes(degree, text):
    assert presenters.dms(degree) == text


def test_dominant_lists_ties():
    groups = {"fire": ["sun", "mars"], "earth": ["moon", "venus"], "air": [], "water": ["pluto"]}
    from cosmocritica.modules.astrology import labels as L

    assert presenters.dominant(groups, L.ELEMENTS) == "Ateş / Toprak · 2 gezegen"


def test_aspect_groups_split_planets_points_and_minors():
    def aspect(a, b, kind, major=True):
        return {
            "a": a,
            "b": b,
            "aspect": kind,
            "orb": 1.0,
            "applying": True,
            "out_of_sign": False,
            "major": major,
        }

    groups = presenters.aspect_groups(
        [
            aspect("sun", "moon", "trine"),
            aspect("moon", "asc", "square"),
            aspect("venus", "chiron", "opposition"),
            aspect("mars", "saturn", "quincunx", major=False),
        ]
    )
    assert [r["key"] for r in groups["planets"]] == ["trine"]
    assert [r["key"] for r in groups["points"]] == ["square", "opposition"]
    assert [r["key"] for r in groups["minor"]] == ["quincunx"]
    assert groups["points"][0]["b"]["is_angle"] is True
