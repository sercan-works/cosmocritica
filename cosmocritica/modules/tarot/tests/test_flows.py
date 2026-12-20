"""Tarot flows: form → services → reading page, without JavaScript."""

from __future__ import annotations

import pytest
from django.test import Client, override_settings
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.accounts.services import export_user_data
from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart, Visibility
from cosmocritica.core.antibot import antibot_data
from cosmocritica.core.testing import BROWSER_UA
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.tarot import kb_keys as K
from cosmocritica.modules.tarot.engine import CARDS
from cosmocritica.modules.tarot.models import TarotText

pytestmark = pytest.mark.django_db

THREE = reverse("tarot:three-create")
DAILY = reverse("tarot:daily-create")
CELTIC = reverse("tarot:celtic-create")
RELATIONSHIP = reverse("tarot:relationship-create")
QUESTION = "Bu yıl yeni bir işe başlamalı mıyım?"
PASSWORD = "Kozmik-Harita-2026!"


def post_data(**overrides) -> dict:
    data = {"topic": "love", "question": QUESTION, "reversals": "on", "picks": "5,17,60"}
    data.update(overrides)
    return {**data, **antibot_data()}


def draw_three(client, **overrides) -> Chart:
    response = client.post(THREE, post_data(**overrides))
    assert response.status_code == 302, response.content.decode()[:800]
    chart = Chart.objects.latest("created_at")
    assert response["Location"] == chart.get_absolute_url()
    return chart


# --- pages ----------------------------------------------------------------------------


def test_urls_are_turkish():
    assert (DAILY, THREE, CELTIC, RELATIONSHIP) == (
        "/tarot/gunun-karti/",
        "/tarot/uc-kart/",
        "/tarot/kelt-haci/",
        "/tarot/iliski/",
    )


@pytest.mark.parametrize("url", [reverse("tarot:index"), DAILY, THREE, CELTIC, RELATIONSHIP])
def test_pages_render(client, url):
    assert client.get(url).status_code == 200


def test_new_chart_chooser_lists_the_spreads(client):
    html = client.get(reverse("charts:new")).content.decode()
    for url in (DAILY, THREE, CELTIC, RELATIONSHIP):
        assert f'href="{url}"' in html


def test_daily_form_has_no_topic_or_question(client):
    html = client.get(DAILY).content.decode()
    assert 'name="topic"' not in html
    assert 'name="question"' not in html
    assert 'name="question"' in client.get(THREE).content.decode()


# --- drawing --------------------------------------------------------------------------


def test_three_card_reading(client):
    chart = draw_three(client)
    assert (chart.module, chart.kind, chart.title) == ("tarot", "three", "Üç kart · Aşk ve ilişkiler")
    assert chart.members.count() == 0
    assert chart.engine_version == "1.0.0"
    result = chart.result
    assert [c["position"] for c in result["cards"]] == ["past", "present", "future"]
    assert len({c["card"] for c in result["cards"]}) == 3
    assert all(c["card"] in CARDS for c in result["cards"])
    assert (result["topic"], result["question"], result["picked"], result["reversals"]) == (
        "love",
        QUESTION,
        True,
        True,
    )
    assert ActivityLog.objects.filter(event=EventType.CHART_CREATED, chart=chart).exists()


def test_question_never_reaches_the_activity_log(client):
    draw_three(client)
    client.post(THREE, post_data(question="x" * 301))  # invalid: logged as a form error
    for row in ActivityLog.objects.all():
        assert QUESTION not in str(row.metadata)
        assert "x" * 301 not in str(row.metadata)


def test_reversals_off(client):
    chart = draw_three(client, reversals="")
    assert not any(c["reversed"] for c in chart.result["cards"])
    assert chart.result["reversals"] is False


def test_unusable_picks_still_draw(client):
    chart = draw_three(client, picks="1,1,999")
    assert chart.result["picked"] is False
    assert len(chart.result["cards"]) == 3


@pytest.mark.parametrize(("url", "size"), [(CELTIC, 10), (RELATIONSHIP, 5)])
def test_larger_spreads(client, url, size):
    response = client.post(url, post_data(picks=""))
    assert response.status_code == 302
    chart = Chart.objects.get()
    assert len(chart.result["cards"]) == size
    html = client.get(response["Location"]).content.decode()
    assert html.count('class="tarot-slot ') == size
    if url == CELTIC:
        assert "is-crossing" in html


# --- the card of the day --------------------------------------------------------------


def test_card_of_the_day_is_drawn_once(client):
    first = client.post(DAILY, antibot_data())
    assert first.status_code == 302
    second = client.post(DAILY, antibot_data())
    assert second["Location"] == first["Location"]
    chart = Chart.objects.get()
    assert (chart.kind, chart.result["topic"], chart.result["question"]) == ("daily", "general", "")
    assert len(chart.result["cards"]) == 1
    assert chart.title.startswith("Günün kartı · ")
    # Asking for the form again opens today's card.
    again = client.get(DAILY)
    assert again.status_code == 302
    assert again["Location"] == chart.get_absolute_url()
    assert "data-daily-drawn" in client.get(reverse("tarot:index")).content.decode()


def test_daily_ignores_a_smuggled_question(client):
    client.post(DAILY, {**antibot_data(), "question": QUESTION, "topic": "career"})
    chart = Chart.objects.get()
    assert (chart.result["topic"], chart.result["question"]) == ("general", "")


# --- invalid and denied ---------------------------------------------------------------


def test_too_long_question_is_rejected(client):
    response = client.post(THREE, post_data(question="x" * 301))
    assert response.status_code == 422
    assert not Chart.objects.exists()
    log = ActivityLog.objects.get(event=EventType.FORM_INVALID)
    assert log.metadata == {"fields": ["question"]}


def test_bot_submit_is_rejected(client):
    response = client.post(THREE, {**post_data(), "website": "http://spam.example"})
    assert response.status_code == 422
    assert ActivityLog.objects.get(event=EventType.FORM_INVALID).metadata["bot"] == "honeypot"


@override_settings(COSMO_RATE_LIMITS={"chart.create": ("1/h",)})
def test_rate_limit(client):
    draw_three(client)
    response = client.post(THREE, post_data())
    assert response.status_code == 429
    assert Chart.objects.count() == 1


# --- the reading page -----------------------------------------------------------------


def write_text(key: str, status=KBStatus.REVIEW, **values) -> None:
    TarotText.objects.filter(key=key).update(status=status, **values)


def test_reading_page_shows_texts(client):
    chart = draw_three(client, reversals="")
    first = chart.result["cards"][0]["card"]
    write_text(K.reading_key(first, "love", "upright"), keynote="Kalbin ilk adımı", summary="Uzun bir metin.")
    write_text(K.position_key("three", "past"), keynote="Bugünü hazırlayanlar")
    write_text(
        K.reading_key(chart.result["cards"][1]["card"], "love", "upright"),
        status=KBStatus.DRAFT,
        keynote="Taslak cümle",
    )
    html = client.get(chart.get_absolute_url()).content.decode()
    assert "Kalbin ilk adımı" in html
    assert "Bugünü hazırlayanlar" in html
    assert "Taslak cümle" not in html  # drafts stay in the admin
    assert "uzman incelemesinden geçiyor" in html
    assert QUESTION in html
    assert 'name="robots" content="noindex, nofollow"' in html


def test_shared_link_hides_the_question(client):
    chart = draw_three(client)
    chart.visibility = Visibility.LINK
    chart.save()
    stranger = Client(headers={"user-agent": BROWSER_UA})
    response = stranger.get(chart.get_absolute_url())
    assert response.status_code == 200
    html = response.content.decode()
    assert QUESTION not in html
    assert "data-chart-actions" not in html


def test_private_reading_is_not_found_for_others(client):
    chart = draw_three(client)
    stranger = Client(headers={"user-agent": BROWSER_UA})
    assert stranger.get(chart.get_absolute_url()).status_code == 404


# --- ownership, panel and export ------------------------------------------------------


def test_login_claims_an_anonymous_reading_and_export_includes_it(client):
    user = User.objects.create_user("ayse@example.com", PASSWORD)
    chart = draw_three(client)
    response = client.post(reverse("account_login"), {"login": "ayse@example.com", "password": PASSWORD})
    assert response.status_code == 302
    chart.refresh_from_db()
    assert chart.owner == user
    panel = client.get(reverse("accounts:charts")).content.decode()
    assert chart.title in panel
    exported = export_user_data(user)["charts"]
    assert exported[0]["module"] == "tarot"
    assert exported[0]["members"] == []
    assert exported[0]["result"]["question"] == QUESTION


def test_admin_pages_show_a_reading_without_people(client):
    chart = draw_three(client)
    admin = Client(headers={"user-agent": BROWSER_UA})
    admin.force_login(User.objects.create_superuser("sahip@example.com", "x" * 12))
    assert admin.get(reverse("admin:index")).status_code == 200
    assert admin.get(reverse("admin:charts_chart_changelist")).status_code == 200
    assert admin.get(reverse("admin:charts_chart_change", args=[chart.pk])).status_code == 200
    assert admin.get(reverse("admin:tarot_tarotcard_changelist")).status_code == 200
    assert admin.get(reverse("admin:tarot_tarottext_changelist") + "?kind=pattern").status_code == 200
