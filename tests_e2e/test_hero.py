"""Hero: transit drawn → submit → morph to the personal chart without a page load."""

import pytest

from cosmocritica.charts.models import Chart
from cosmocritica.geo.models import City, Country
from cosmocritica.geo.normalize import tr_fold

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def izmir(db):
    tr = Country.objects.create(code="TR", name="Turkey", name_tr="Türkiye")
    return City.objects.create(
        geonameid=311046,
        name="İzmir",
        display_name="İzmir, Türkiye",
        search_key=tr_fold("İzmir"),
        country=tr,
        latitude="38.412720",
        longitude="27.138380",
        timezone="Europe/Istanbul",
        population=2_500_000,
    )


def fill_hero(page, *, pick_city: bool = True):
    page.fill("#id_name", "Ayşe")
    page.fill("#id_birth_date", "1985-06-15")
    page.fill("#id_birth_time", "14:30")
    page.fill("[data-city-input]", "izmir")
    if pick_city:
        page.wait_for_selector("[data-city-results] li")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
    page.wait_for_timeout(2100)  # anti-bot: humans take more than two seconds


def test_hero_morphs_transit_into_the_personal_chart(live_server, page, izmir, console_errors):
    page.goto(f"{live_server.url}/")
    assert page.locator("[data-hero] .bg-gate.c1-t").count() >= 8  # today's sky, server-rendered
    page.evaluate("window.__marker = 42")
    fill_hero(page)
    page.click("[data-submit]")
    page.wait_for_selector("[data-hero-result] [data-chart-summary]")
    page.wait_for_timeout(1500)  # let the morph finish

    assert page.evaluate("window.__marker") == 42  # no navigation happened
    assert page.url == f"{live_server.url}/"
    assert page.locator("[data-hero] .bg-gate.c1-t").count() == 0
    assert page.locator("[data-hero] .bg-gate.c1-p, [data-hero] .bg-gate.c1-d").count() > 10
    assert page.locator("[data-hero-result] [data-attr=type] dd").inner_text() == "Jeneratör"
    chart = Chart.objects.get()
    assert page.locator("[data-full-chart]").get_attribute("href") == chart.get_absolute_url()

    page.click("[data-hero-reset]")
    page.wait_for_timeout(1200)
    assert page.locator("[data-hero] .bg-gate.c1-t").count() >= 8
    assert page.locator("[data-hero-form]").is_visible()
    assert console_errors == []


def test_hero_shows_validation_errors_in_place(live_server, page, izmir):
    page.goto(f"{live_server.url}/")
    page.evaluate("window.__marker = 1")
    page.wait_for_timeout(2100)
    page.click("[data-submit]")
    page.wait_for_selector("[data-hero-form] .errorlist")
    assert page.evaluate("window.__marker") == 1
    assert not Chart.objects.exists()


def test_hero_respects_reduced_motion(live_server, browser, izmir):
    context = browser.new_context(reduced_motion="reduce")
    page = context.new_page()
    page.goto(f"{live_server.url}/")
    fill_hero(page)
    page.click("[data-submit]")
    page.wait_for_selector("[data-hero-result] [data-chart-summary]")
    # No animation: the personal state is applied at once.
    assert page.locator("[data-hero] .bg-gate.c1-t").count() == 0
    context.close()


def test_hero_works_without_javascript(live_server, browser, izmir):
    context = browser.new_context(java_script_enabled=False)
    page = context.new_page()
    page.goto(f"{live_server.url}/")
    fill_hero(page, pick_city=False)  # no autocomplete: the server resolves "izmir"
    page.click("[data-submit]")
    page.wait_for_load_state()
    chart = Chart.objects.get()
    assert page.url == f"{live_server.url}{chart.get_absolute_url()}"
    assert "Jeneratör" in page.content()
    context.close()
