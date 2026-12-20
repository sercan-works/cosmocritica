"""Card library pages, card links in readings, the sitemap and the admin dashboard panels."""

from __future__ import annotations

import pytest
from django.urls import reverse
from django.utils import timezone

from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.tarot import admin_hooks
from cosmocritica.modules.tarot import kb_keys as K
from cosmocritica.modules.tarot.models import TarotCard, TarotText

from .test_flows import draw_three

pytestmark = pytest.mark.django_db

ACE = "/tarot/kartlar/kupa-asi/"
BODY = "## Kartta ne görülür\nBir buluttan uzanan el.\n\n## Düz geldiğinde\nSevgi.\n\n## Ters geldiğinde\nBoşluk."


def write_card(key="cups-01", status=KBStatus.REVIEW, **values):
    values = {
        "keynote": "Taşan bir kalp",
        "summary": "Yeni bir duygunun başlangıcı.",
        "body_md": BODY,
        "seo_description": "Kupa Ası kartının anlamı.",
        "upright_keywords": "Yeni sevgi\nŞefkat",
        "reversed_keywords": "İçsel boşluk",
        **values,
    }
    TarotCard.objects.filter(key=key).update(status=status, **values)


def write_readings(card="cups-01", status=KBStatus.REVIEW):
    for topic in ("general", "love", "career"):
        for orientation in ("upright", "reversed"):
            TarotText.objects.filter(key=K.reading_key(card, topic, orientation)).update(
                status=status, keynote=f"{topic}-{orientation}", summary=f"{topic} {orientation} metni."
            )


# --- the library -----------------------------------------------------------------------


def test_library_urls():
    assert reverse("tarot:cards") == "/tarot/kartlar/"
    assert reverse("tarot:card", args=["kupa-asi"]) == ACE
    assert TarotCard.objects.get(key="cups-01").get_absolute_url() == ACE


def test_index_links_to_the_library(client):
    html = client.get(reverse("tarot:index")).content.decode()
    assert 'href="/tarot/kartlar/"' in html


def test_library_lists_every_card_by_group(client):
    write_card()
    write_card("cups-02", status=KBStatus.DRAFT, keynote="Gizli taslak cümle")
    html = client.get(reverse("tarot:cards")).content.decode()
    assert html.count("data-card=") == 78
    for anchor in ("buyuk-arkana", "asalar", "kupalar", "kiliclar", "tilsimlar"):
        assert f'id="{anchor}"' in html
    assert f'href="{ACE}"' in html
    assert "Taşan bir kalp" in html
    assert "Gizli taslak cümle" not in html  # a draft shows its name only
    assert 'loading="lazy"' in html


def test_card_page_shows_its_texts_and_readings(client):
    write_card()
    write_readings()
    response = client.get(ACE)
    html = response.content.decode()
    assert response.status_code == 200
    for text in ("Kupa Ası", "Taşan bir kalp", "Kartta ne görülür", "Yeni sevgi", "İçsel boşluk"):
        assert text in html, text
    assert html.count("data-topic=") == 3
    assert "love-reversed" in html
    assert "<dt>Element</dt>" in html
    assert 'href="/tarot/kartlar/#kupalar"' in html
    # Neighbours in deck order: the King of Wands before, the Two of Cups after.
    assert 'href="/tarot/kartlar/asa-krali/" rel="prev"' in html
    assert 'href="/tarot/kartlar/kupa-ikilisi/" rel="next"' in html
    # Under review: readable, with a note, not indexed.
    assert "uzman incelemesinden geçiyor" in html
    assert response["X-Robots-Tag"] == "noindex"
    assert '<meta name="robots" content="noindex">' in html


def test_major_card_shows_its_numeral_and_correspondence(client):
    html = client.get("/tarot/kartlar/olum/").content.decode()
    assert "XIII" in html
    assert "Akrep (burç)" in html
    first = client.get("/tarot/kartlar/deli/").content.decode()
    assert 'rel="prev"' not in first  # the Fool opens the deck


def test_published_card_is_indexable(client):
    write_card(status=KBStatus.PUBLISHED)
    response = client.get(ACE)
    html = response.content.decode()
    assert "X-Robots-Tag" not in response
    assert '<meta name="description" content="Kupa Ası kartının anlamı.">' in html
    assert "uzman incelemesinden" not in html


def test_draft_card_shows_its_structure_only(client):
    write_card(status=KBStatus.DRAFT)
    write_readings()
    response = client.get(ACE)
    html = response.content.decode()
    assert response.status_code == 200
    assert "Taşan bir kalp" not in html
    assert "Yeni sevgi" not in html
    assert "data-topic=" not in html
    assert "açıklaması hazırlanıyor" in html
    assert response["X-Robots-Tag"] == "noindex"


def test_unknown_card_is_not_found(client):
    assert client.get("/tarot/kartlar/yok-boyle-kart/").status_code == 404


def test_card_view_is_logged(client):
    client.get(ACE)
    log = ActivityLog.objects.get(event=EventType.KB_VIEWED)
    assert (log.object_type, log.object_key) == ("tarot.card", "cups-01")


# --- readings link to card pages -------------------------------------------------------


def test_reading_links_to_card_pages_out_of_draft(client):
    chart = draw_three(client)
    keys = [d["card"] for d in chart.result["cards"]]
    TarotCard.objects.filter(key__in=keys).update(status=KBStatus.REVIEW)
    TarotCard.objects.filter(key=keys[2]).update(status=KBStatus.DRAFT)
    html = client.get(chart.get_absolute_url()).content.decode()
    for key in keys[:2]:
        assert f'href="{TarotCard.objects.get(key=key).get_absolute_url()}"' in html
    assert f'href="{TarotCard.objects.get(key=keys[2]).get_absolute_url()}"' not in html


# --- sitemap ---------------------------------------------------------------------------


def test_sitemap_lists_the_library_and_published_cards_only(client):
    TarotCard.objects.update(status=KBStatus.REVIEW)
    write_card(status=KBStatus.PUBLISHED)
    xml = client.get("/sitemap.xml").content.decode()
    assert "/tarot/kartlar/</loc>" in xml
    assert f"{ACE}</loc>" in xml
    assert "/tarot/kartlar/kupa-ikilisi/</loc>" not in xml


# --- admin dashboard -------------------------------------------------------------------


def test_dashboard_panels(client, settings, django_assert_max_num_queries):
    first = draw_three(client)
    draw_three(client, topic="career")
    first.result["ai"] = {
        "text": "…",
        "model": "claude-opus-5-5",
        "created_at": timezone.now().isoformat(),
        "usage": {"input_tokens": 1200, "output_tokens": 640, "cache_read_input_tokens": 900},
    }
    first.save(update_fields=["result", "updated_at"])
    Chart.objects.filter(pk=first.pk).update(updated_at=timezone.now())

    with django_assert_max_num_queries(3):
        spreads, cards, summaries = admin_hooks.dashboard_panels()

    assert spreads["items"] == [{"label": "Üç kart", "value": 2, "percent": 100, "note": "2 · %100"}]
    assert sum(item["value"] for item in cards["items"]) == 6
    assert all(" kez · " in item["note"] for item in cards["items"])
    assert "kapalı" in summaries["title"]  # no API key in tests
    by_label = {item["label"]: item for item in summaries["items"]}
    assert by_label["Bugün yazılan"]["value"] == 1
    assert by_label["Son 30 gün"]["note"] == "1 özet · ~$0.02"
    assert by_label["Bugün istenen (günlük tavan 300)"]["note"] == "0 / 300"


def test_dashboard_renders_with_tarot_panels(client):
    from cosmocritica.accounts.models import User

    owner = User.objects.create_superuser(email="owner@example.com", password="Kozmik-Harita-2026!")
    client.force_login(owner)
    draw_three(client)
    html = client.get(reverse("admin:index")).content.decode()
    assert "Tarot · son 30 günün açılımları" in html
    assert "en çok çıkan kartları" in html
