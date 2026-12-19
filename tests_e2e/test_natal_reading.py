"""The natal reading in a real browser: interpretation cards open on click, from a link,
and all at once."""

import re

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def create_natal_chart(page, base: str) -> None:
    page.goto(base + reverse("astrology:natal-create"))
    page.fill("#id_name", "Ayşe")
    page.fill("#id_birth_date", "1985-06-15")
    page.fill("#id_birth_time", "14:30")
    page.fill("[data-city-input]", "izmir")
    page.wait_for_selector("[data-city-results] li")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_timeout(2100)  # anti-bot: humans take more than two seconds
    page.click("[data-submit]")
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))


def test_reading_cards_open(live_server, page, cities, console_errors):
    create_natal_chart(page, live_server.url)
    sun = page.locator("#p-sun")
    sun_text = sun.locator("[data-part=sign]")

    # Closed by default: the one-line reading shows, the full text does not.
    assert sun.locator(".placement__keynote").first.is_visible()
    assert not sun_text.is_visible()

    # A click on the card opens it.
    sun.locator("summary").click()
    assert sun_text.is_visible()
    sun.locator("summary").click()
    assert not sun_text.is_visible()

    # A planet chip in a house opens that house, then the planet's card.
    house = page.locator("details[data-house]").filter(has=page.locator('a[href="#p-mars"]')).first
    house.locator("summary").click()
    house.locator('a[href="#p-mars"]').click()
    assert page.locator("#p-mars [data-part=sign]").is_visible()

    # An aspect card reads the pair in plain words.
    aspect = page.locator("[data-aspect-card]").first
    aspect.locator("summary").click()
    assert aspect.locator(".reading-card__body p").first.is_visible()

    # The money card lists what grows abundance and what blocks it.
    money = page.locator("#p-money")
    assert not money.locator("[data-list=toward]").is_visible()
    money.locator("summary").click()
    assert money.locator("[data-list=toward] li").count() == 5
    assert money.locator("[data-list=release]").is_visible()

    # The wider aspects fold away; a link into them opens the group and the card.
    more = page.locator("details[data-more]")
    hidden_card = more.locator("[data-aspect-card]").first
    assert not hidden_card.is_visible()
    page.evaluate("id => { location.hash = id; }", hidden_card.get_attribute("id"))
    hidden_card.locator(".reading-card__body p").first.wait_for(state="visible")
    more.locator("summary").first.click()
    assert not hidden_card.is_visible()

    # One button opens every card, then closes them all.
    expand = page.locator("[data-expand-all]")
    assert expand.is_visible()
    expand.click()
    assert expand.get_attribute("aria-pressed") == "true"
    assert expand.inner_text() == "Tüm yorumları kapat"
    assert page.locator("details[data-card]:not([open]), details[data-more]:not([open])").count() == 0
    expand.click()
    assert page.locator("details[data-card][open], details[data-more][open]").count() == 0
    assert expand.inner_text() == "Tüm yorumları aç"

    # A shared link to a card arrives with that card open.
    page.goto(page.url.split("#")[0] + "#p-moon")
    assert page.locator("#p-moon [data-part=sign]").is_visible()
    assert console_errors == []
