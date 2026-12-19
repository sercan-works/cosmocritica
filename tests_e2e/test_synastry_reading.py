"""The synastry reading in a real browser: scores up front, named messages that open on
click, and links from the summary into the areas."""

import re

import pytest
from django.core.management import call_command
from django.urls import reverse

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PEOPLE = (("Ayşe", "1985-06-15", "14:30"), ("Mehmet", "1982-02-03", "08:10"))


def create_synastry_chart(page, base: str) -> None:
    page.goto(base + reverse("astrology:synastry-create"))
    for index, (name, day, time) in enumerate(PEOPLE):
        member = page.locator(f"[data-member][data-index='{index}']")
        page.fill(f"#id_members-{index}-name", name)
        page.fill(f"#id_members-{index}-birth_date", day)
        page.fill(f"#id_members-{index}-birth_time", time)
        member.locator("[data-city-input]").fill("izmir")
        member.locator("[data-city-results] li").first.wait_for()
        member.locator("[data-city-input]").press("ArrowDown")
        member.locator("[data-city-input]").press("Enter")
    page.check("#id_third_party_ack")
    page.wait_for_timeout(2100)  # anti-bot: humans take more than two seconds
    page.click("[data-submit]")
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))


def test_synastry_reading(live_server, page, cities, console_errors):
    call_command("seed_legal", verbosity=0)
    create_synastry_chart(page, live_server.url)

    harmony = int(page.locator("[data-harmony]").get_attribute("data-harmony"))
    tension = int(page.locator("[data-tension]").get_attribute("data-tension"))
    assert harmony + tension == 100
    assert page.locator("[data-area-row]").count() == 6

    # A message is closed: the named one-liner shows, the longer text does not.
    message = page.locator("[data-area=moods] [data-message]").first
    assert re.search("Ayşe|Mehmet", message.locator(".message__text").inner_text())
    body = message.locator(".reading-card__body p").first
    assert not body.is_visible()
    message.locator("summary").click()
    assert body.is_visible()

    # The headings at a glance link to their sections.
    page.locator("[data-area-row=duty] a").click()
    assert page.url.endswith("#alan-duty")

    # The strongest contacts link to their open card.
    top = page.locator("[data-top-contacts] a").first
    target = top.get_attribute("href").lstrip("#")
    top.click()
    assert page.locator(f"#{target} .reading-card__body p").first.is_visible()

    # A house overlay card reads one person's planet in the other's house.
    overlay = page.locator("[data-overlay-card]").first
    overlay.locator("summary").click()
    assert overlay.locator(".reading-card__body p").is_visible()

    # Every card opens at once, and the technical tab still has the wheel.
    page.locator("[data-expand-all]").click()
    assert page.locator("details[data-card]:not([open]), details[data-more]:not([open])").count() == 0
    page.click("a.tab >> text=Teknik ayrıntılar")
    page.locator(".wheel--bi").wait_for()
    assert console_errors == []
