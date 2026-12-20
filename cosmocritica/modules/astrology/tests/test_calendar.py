"""Transit calendar: the natal chart's ``?takvim=`` view, its month grid and the chosen day."""

from __future__ import annotations

from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from cosmocritica.charts.models import Chart
from cosmocritica.core.antibot import antibot_data
from cosmocritica.modules.astrology import daily_reading, services
from cosmocritica.modules.astrology.models import AstroText

NATAL = reverse("astrology:natal-create")


def post(city, **overrides) -> dict:
    data = {
        "name": "Ayşe",
        "birth_date": "1985-06-15",
        "time_accuracy": "exact",
        "birth_time": "14:30",
        "place": city.display_name,
        "city_id": str(city.pk),
        "time_window": "60",
        **antibot_data(),
    }
    data.update(overrides)
    return data


@pytest.fixture
def chart(client, cities):
    client.post(NATAL, post(cities["izmir"]))
    return Chart.objects.get()


def page(client, chart, value: str = "") -> str:
    response = client.get(chart.get_absolute_url(), {"takvim": value})
    assert response.status_code == 200
    return response.content.decode()


# --- parsing and the grid ----------------------------------------------------------------


def test_parse_calendar_accepts_a_day_a_month_or_nothing():
    today = timezone.localdate()
    assert services.parse_calendar("2030-05-17") == (date(2030, 5, 1), date(2030, 5, 17), False)
    assert services.parse_calendar("2030-05") == (date(2030, 5, 1), date(2030, 5, 1), False)
    assert services.parse_calendar(f"{today:%Y-%m}") == (today.replace(day=1), today, False)
    assert services.parse_calendar("") == (today.replace(day=1), today, False)


@pytest.mark.parametrize("value", ["yarın", "2030-13", "2030-02-30", "1700-01-01", "2150-06"])
def test_parse_calendar_falls_back_to_today(value):
    today = timezone.localdate()
    assert services.parse_calendar(value) == (today.replace(day=1), today, True)


@pytest.mark.parametrize(
    ("month", "first", "days"),
    [
        (date(2026, 12, 1), date(2026, 11, 30), 35),  # Tuesday 1st → from Monday 30 Nov
        (date(2027, 2, 1), date(2027, 2, 1), 28),  # Monday 1st, 28 days: exactly four weeks
        (date(2026, 8, 1), date(2026, 7, 27), 42),  # Saturday 1st, 31 days: six weeks
    ],
)
def test_grid_span_covers_whole_weeks(month, first, days):
    assert daily_reading.grid_span(month) == (first, days)
    assert first.weekday() == 0


def test_day_boundaries_are_local_midnights():
    bounds = services.day_boundaries(date(2026, 12, 1), 2)
    assert [timezone.localtime(b).strftime("%d %H:%M") for b in bounds] == [
        "01 00:00",
        "02 00:00",
        "03 00:00",
    ]


# --- the page ----------------------------------------------------------------------------


def test_calendar_page_shows_the_month_and_the_chosen_day(client, chart):
    html = page(client, chart, "2026-12-24")
    assert "data-calendar-grid" in html
    assert 'data-month="2026-12"' in html
    assert html.count('class="cal-day ') == 35
    assert 'aria-current="date"' in html
    assert 'data-day-reading="2026-12-24"' in html
    # 24 December 2026: full moon in Cancer (01:28 UTC = 04:28 in Istanbul).
    assert "Dolunay · Yengeç" in html
    assert "04:28" in html
    assert "Gökyüzünde bu ay" in html
    assert "Yeni Ay · Yay" in html  # 9 December
    assert 'href="?takvim=2026-12-23#gun"' in html
    assert 'href="?takvim=2026-11"' in html
    assert 'href="?takvim=2027-01"' in html


def test_calendar_tab_is_on_every_natal_view(client, chart):
    url = chart.get_absolute_url()
    for query in ("", "?teknik", "?transit=", "?takvim="):
        html = client.get(url + query).content.decode()
        assert f'href="{url}?takvim="' in html


def test_bad_calendar_value_shows_today_with_a_notice(client, chart):
    html = page(client, chart, "yarın")
    assert "bugün gösteriliyor" in html
    assert f'data-day-reading="{timezone.localdate():%Y-%m-%d}"' in html


def test_day_reads_its_texts(client, chart):
    texts = {
        "day:": ("Günün tonu metni", "Günün özeti"),
        "tr_sign:moon:": ("Ay burcu metni", "Ay burcu özeti"),
        "sky:full_moon": ("Dolunay metni", "Dolunay özeti"),
    }
    for prefix, (keynote, summary) in texts.items():
        AstroText.objects.filter(key__startswith=prefix).update(
            keynote=keynote, summary=summary, status="review"
        )
    html = page(client, chart, "2026-12-24")
    for keynote, summary in texts.values():
        assert keynote in html
        assert summary in html


def test_transit_cards_fall_back_to_the_aspect_text(client, chart):
    AstroText.objects.filter(key__startswith="tr_pair:").update(keynote="", summary="")
    AstroText.objects.filter(key__startswith="aspect:").update(keynote="Açı türü metni", summary="Açı özeti")
    html = page(client, chart, "2026-12-24")
    assert "data-transit-card" in html
    assert "Açı türü metni" in html


def test_calendar_without_birth_time(client, cities):
    client.post(NATAL, post(cities["izmir"], time_accuracy="unknown", birth_time=""))
    chart = Chart.objects.get()
    html = page(client, chart, "2026-12-24")
    assert "Doğum saatiniz bilinmediği için" in html
    assert "evinizde" not in html
    assert 'data-transit-card="moon-' not in html
    assert '-asc"' not in html
    assert '-mc"' not in html
