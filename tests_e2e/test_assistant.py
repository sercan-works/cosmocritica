"""The private AI assistant in a real browser: a tool round streams, the answer stays after reload,
and a chart page opens it with the question ready."""

import re

import pytest
from django.conf import settings as django_settings
from django.test import Client
from django.urls import reverse
from playwright.sync_api import expect

from cosmocritica.accounts.models import User
from cosmocritica.assistant import chat
from cosmocritica.assistant.tests.conftest import FakeClient, grant, make_person, message, text, tool_use
from cosmocritica.charts.models import Chart, ChartMember

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def signed_in_member(live_server, page, cities):
    member = grant(User.objects.create_user("uye@example.com", "x" * 12))
    make_person(member, name="Ayşe", city=cities["izmir"], is_self=True)
    client = Client()
    client.force_login(member)
    cookie = client.cookies[django_settings.SESSION_COOKIE_NAME].value
    page.context.add_cookies(
        [{"name": django_settings.SESSION_COOKIE_NAME, "value": cookie, "url": live_server.url}]
    )
    return member


@pytest.fixture
def fake_ai(settings, monkeypatch):
    settings.ANTHROPIC_API_KEY = "test-key"
    client = FakeClient()
    client.script = [
        message(text("Kişilerinize bakıyorum."), tool_use("list_people", {}), stop_reason="tool_use"),
        message(text("**Ayşe** kayıtlı kişileriniz arasında.\n\n- Tip: Jeneratör")),
        message(text("Elbette, devam edelim.")),
    ]
    monkeypatch.setattr(chat, "get_client", lambda: client)
    return client


def test_chat_streams_a_tool_round_and_keeps_the_answer(
    live_server, page, console_errors, signed_in_member, fake_ai
):
    page.goto(live_server.url + reverse("assistant:index"))
    expect(page.locator("[data-assistant-intro]")).to_be_visible()
    page.fill("[data-assistant-input]", "Ayşe kayıtlı mı?")
    page.get_by_role("button", name="Gönder").click()

    turn = page.locator(".assistant-turn").last
    expect(turn.locator(".assistant-tool")).to_have_text("Kişileriniz", timeout=10000)
    expect(turn.locator(".assistant-text strong")).to_have_text("Ayşe")
    expect(turn.locator(".assistant-text li")).to_have_text("Tip: Jeneratör")
    page.wait_for_url(re.compile(r"/asistan/[0-9a-f-]{36}/$"))
    expect(page.locator("[data-assistant-new]")).to_have_count(0)  # depth is chosen once
    expect(page.locator("[data-assistant-intro]")).to_have_count(0)

    page.fill("[data-assistant-input]", "Devam et")
    page.press("[data-assistant-input]", "Enter")
    expect(page.locator(".assistant-turn")).to_have_count(2, timeout=10000)
    expect(page.locator(".assistant-turn").last.locator(".assistant-text")).to_have_text(
        "Elbette, devam edelim."
    )

    page.reload()
    expect(page.locator(".assistant-turn")).to_have_count(2)
    expect(page.locator(".assistant-prompt").first).to_have_text("Ayşe kayıtlı mı?")
    expect(page.locator(".assistant-list a[aria-current=page]")).to_have_text("Ayşe kayıtlı mı?")
    assert console_errors == []


def test_chart_page_opens_the_assistant_with_the_question_ready(
    live_server, page, console_errors, signed_in_member, fake_ai
):
    ayse = signed_in_member.people.get()
    chart = Chart.objects.create(module="humandesign", kind="personal", title="Ayşe", owner=signed_in_member)
    ChartMember.objects.create(chart=chart, person=ayse, role="self", order=0)

    page.goto(live_server.url + chart.get_absolute_url())
    page.get_by_role("link", name="AI ile incele").click()
    expect(page.locator(".assistant-focus")).to_contain_text("Ayşe · Human Design haritası")
    expect(page.locator("[data-assistant-input]")).to_have_value(re.compile(r"^Ayşe için Human Design"))
    expect(page.locator("select[name=model]")).to_have_value("claude-sonnet-5-5")
    page.get_by_role("button", name="Gönder").click()

    expect(page.locator(".assistant-turn .assistant-text strong")).to_have_text("Ayşe", timeout=10000)
    expect(page.locator(".assistant-focus")).to_have_count(0)
    expect(page.locator("[data-assistant-meta]")).to_have_text("Claude Sonnet 5.5 · Standart")
    first = fake_ai.calls[0]["messages"][0]["content"][0]["text"]
    assert f"person_id: {ayse.public_id}" in first
    assert console_errors == []
