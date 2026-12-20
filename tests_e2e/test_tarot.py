"""Tarot in a real browser: cards are picked from the fan, then turn over one by one."""

import re
import time
from io import StringIO
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from django.core.management import call_command
from django.urls import reverse
from playwright.sync_api import expect

from cosmocritica.modules.tarot import ai

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

SUMMARY = "Kartlarınız bir dönüşümü anlatıyor.\n\nBu, yavaş ama kararlı bir ilerleme olabilir."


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


# --- AI summary, with a fake Anthropic client in the live server's process ---------------


class SlowStream:
    """Text arrives in small pieces, as from the API, so the page shows it growing."""

    def __init__(self, error=None):
        self.error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        for piece in SUMMARY.split(" "):
            time.sleep(0.05)
            if self.error:
                raise self.error
            yield piece + " "

    def get_final_message(self):
        usage = SimpleNamespace(
            input_tokens=1200,
            output_tokens=640,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=900,
            iterations=None,
        )
        return SimpleNamespace(
            stop_reason="end_turn",
            stop_details=None,
            model="claude-opus-5-5",
            content=[SimpleNamespace(type="text", text=SUMMARY)],
            usage=usage,
        )


@pytest.fixture
def fake_ai(settings, monkeypatch):
    settings.ANTHROPIC_API_KEY = "test-key"
    call_command("seed_legal", stdout=StringIO())
    state = SimpleNamespace(error=None)
    client = SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(stream=lambda **_: SlowStream(state.error)))
    )
    monkeypatch.setattr(ai, "get_client", lambda: client)
    return state


def draw_three(live_server, page):
    page.goto(live_server.url + reverse("tarot:three-create"))
    page.locator(".tarot-fan__card").first.wait_for()
    page.get_by_role("button", name="Benim yerime seç").click()
    page.wait_for_timeout(2100)
    page.locator("[data-submit]").click()
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))


def test_ai_summary_streams_and_stays(live_server, page, console_errors, fake_ai):
    draw_three(live_server, page)
    section = page.locator("#yorum")
    button = section.get_by_role("button", name="Kartlarımı yorumla")
    button.click()
    assert page.locator("[data-ai-form]").count() == 1  # consent first: the browser holds the form
    section.locator("input[name=ai_consent]").check()
    button.click()

    output = section.locator("[data-ai-output]")
    expect(output).to_have_class(re.compile(r"is-streaming"))  # text grows while it arrives
    expect(page.locator("[data-ai-form]")).to_have_count(0, timeout=10000)
    expect(output.locator("p")).to_have_count(2)
    expect(output).not_to_have_class(re.compile(r"is-streaming"))
    expect(output.locator("p").first).to_have_text("Kartlarınız bir dönüşümü anlatıyor.")
    expect(section.locator("[data-ai-note]")).to_be_visible()  # not advice, said at once

    page.reload()  # written once, kept with the reading
    expect(page.locator("[data-ai-summary] p")).to_have_count(2)
    assert page.locator("[data-ai-form]").count() == 0
    assert console_errors == []


def test_ai_summary_error_lets_the_reader_try_again(live_server, page, console_errors, fake_ai):
    fake_ai.error = anthropic.APIConnectionError(
        request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    )
    draw_three(live_server, page)
    section = page.locator("#yorum")
    section.locator("input[name=ai_consent]").check()
    section.get_by_role("button", name="Kartlarımı yorumla").click()

    error = section.locator("[data-ai-error]")
    expect(error).to_be_visible(timeout=10000)
    expect(error).to_contain_text("yorum oluşturulamadı")
    expect(section.locator("[data-ai-output]")).to_be_hidden()
    expect(section.get_by_role("button", name="Kartlarımı yorumla")).to_be_enabled()
    expect(section.locator("[data-ai-note]")).to_be_hidden()

    fake_ai.error = None  # a second try goes through
    section.get_by_role("button", name="Kartlarımı yorumla").click()
    expect(page.locator("[data-ai-form]")).to_have_count(0, timeout=10000)
    expect(error).to_be_hidden()
    assert console_errors == []
