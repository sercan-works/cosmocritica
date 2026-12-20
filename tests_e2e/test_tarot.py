"""Tarot in a real browser: cards are picked from the fan, then turn over one by one."""

import re

import pytest
from django.urls import reverse
from playwright.sync_api import expect

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def test_three_card_draw_and_reveal(live_server, page, console_errors):
    page.goto(live_server.url + reverse("tarot:three-create"))
    fan = page.locator(".tarot-fan__card")
    fan.first.wait_for()
    assert fan.count() == 78
    submit = page.locator("[data-submit]")
    assert submit.is_disabled()

    for index in (5, 30, 61):
        fan.nth(index).press("Enter")  # by keyboard: the cards overlap in the arc
    assert page.locator(".tarot-fan__card[aria-pressed=true]").count() == 3
    assert page.input_value("input[name=picks]") == "5,30,61"
    assert fan.nth(10).is_disabled()  # the spread is full
    assert submit.is_enabled()

    page.wait_for_timeout(2100)  # anti-bot: humans take more than two seconds
    submit.click()
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))

    # The owner's first look: face down, then every card turns over.
    cards = page.locator("[data-tarot-reading] .tarot-card")
    assert cards.count() == 3
    assert page.locator("[data-tarot-reading][data-reveal]").count() == 1
    expect(page.locator(".tarot-card.is-face-down")).to_have_count(0, timeout=5000)
    images = page.locator(".tarot-card__img")
    for i in range(3):
        assert images.nth(i).evaluate("img => img.complete && img.naturalWidth === 480")

    # A second look shows the cards at once.
    page.reload()
    assert page.locator(".tarot-card.is-face-down").count() == 0
    assert console_errors == []


def test_random_pick_and_celtic_cross(live_server, page, console_errors):
    page.goto(live_server.url + reverse("tarot:celtic-create"))
    page.locator(".tarot-fan__card").first.wait_for()
    page.get_by_role("button", name="Benim yerime seç").click()
    assert page.locator(".tarot-fan__card[aria-pressed=true]").count() == 10
    page.wait_for_timeout(2100)
    page.locator("[data-submit]").click()
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))
    assert page.locator("[data-tarot-reading] .tarot-card").count() == 10
    assert page.locator(".tarot-card.is-crossing").count() == 1
    assert console_errors == []


def test_reduced_motion_shows_cards_at_once(live_server, browser, console_errors):
    context = browser.new_context(reduced_motion="reduce")
    page = context.new_page()
    page.goto(live_server.url + reverse("tarot:daily-create"))
    page.locator(".tarot-fan__card").first.wait_for()
    page.locator(".tarot-fan__card").nth(40).press("Enter")
    page.wait_for_timeout(2100)
    page.locator("[data-submit]").click()
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))
    page.wait_for_timeout(100)
    assert page.locator(".tarot-card.is-face-down").count() == 0
    context.close()
