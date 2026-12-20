"""The transit calendar in a real browser: the month grid, a click on a day, transit cards
that open on click, and moving between months and days."""

import re

import pytest

from tests_e2e.test_natal_reading import create_natal_chart

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_transit_calendar(live_server, page, cities, console_errors):
    create_natal_chart(page, live_server.url)
    chart_url = page.url
    page.click("nav.tabs >> text=Takvim")
    page.wait_for_url(re.compile(r"\?takvim=$"))
    assert page.locator("[data-calendar-grid] .cal-day").count() >= 28
    assert page.locator('[aria-current="date"]').count() == 1

    # December 2026: the full moon on the 24th, read on its day.
    page.goto(chart_url + "?takvim=2026-12")
    assert page.locator("[data-month]").get_attribute("data-month") == "2026-12"
    page.locator('[data-day="2026-12-24"]').click()
    page.wait_for_url(re.compile(r"\?takvim=2026-12-24#gun$"))
    assert page.locator("[data-day-reading]").get_attribute("data-day-reading") == "2026-12-24"
    assert "Dolunay" in page.locator("[data-day-sky]").inner_text()
    assert page.locator("[data-day-band]").is_visible()
    assert page.locator("[data-day-moon] .placement__keynote").first.is_visible()

    # A transit card is closed; a click opens its text.
    card = page.locator("[data-transit-card]").first
    body = card.locator(".reading-card__body p").first
    assert card.locator(".message__text").is_visible()
    assert not body.is_visible()
    card.locator("summary").click()
    assert body.is_visible()

    # Day and month steps.
    page.click("[data-day-next]")
    page.wait_for_url(re.compile(r"\?takvim=2026-12-25#gun$"))
    page.click("[data-month-next]")
    page.wait_for_url(re.compile(r"\?takvim=2027-01$"))
    assert page.locator("[data-month]").get_attribute("data-month") == "2027-01"

    # The month lists link to their days.
    page.locator("[data-month-sky] a").first.click()
    page.wait_for_url(re.compile(r"\?takvim=2027-01-\d\d#gun$"))
    assert console_errors == []


def test_calendar_on_a_phone(live_server, page, cities):
    page.set_viewport_size({"width": 390, "height": 844})
    create_natal_chart(page, live_server.url)
    page.goto(page.url + "?takvim=2026-12-24")
    grid = page.locator("[data-calendar-grid]").bounding_box()
    reading = page.locator("[data-day-reading]").bounding_box()
    highlights = page.locator("[data-highlights]").bounding_box()
    assert grid["width"] <= 390
    # On a phone the chosen day comes straight after the grid; the month lists follow it.
    assert grid["y"] < reading["y"] < highlights["y"]
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
