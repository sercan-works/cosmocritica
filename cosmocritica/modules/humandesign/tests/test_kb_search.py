"""Knowledge-base search, sitemap entries and admin status actions."""

from __future__ import annotations

import pytest
from django.test import override_settings
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.humandesign import models as m
from cosmocritica.modules.humandesign.kb_search import jump_url, search, to_tsquery
from cosmocritica.modules.humandesign.kb_sections import gate_line_url, kb_url

pytestmark = pytest.mark.django_db

SEARCH = reverse("humandesign:kb-search")


def titles(query: str) -> list[str]:
    return [hit.title for hit in search(query)]


def test_query_is_folded_into_safe_prefix_terms():
    assert to_tsquery("IŞIK  güç") == "isik:* & guc:*"
    assert to_tsquery("'; DROP & | !:*") == "drop:*"
    assert to_tsquery("—") == ""


@pytest.mark.parametrize("query", ["güç", "GÜÇ", "guc", "Guç"])
def test_turkish_letters_and_case_match(query):
    assert titles(query)[:2] == ["34. Kapı · Güç", "34-57 · Güç"]


def test_terms_are_prefixes():
    assert titles("guc bece")[0] == "14. Kapı · Güç Becerileri"
    assert "Güneş" in titles("gü")


def test_title_matches_rank_above_body_matches():
    hits = search("sakral")
    assert {hits[0].section, hits[1].section} == {"center", "authority"}
    assert all(h.rank >= hits[-1].rank for h in hits)


def test_all_terms_must_match():
    assert titles("kalp merkez")[0] == "Kalp (Ego)"
    assert titles("sakral zzzz") == []


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("34", kb_url("gate", 34)),
        ("57-34", kb_url("channel", "34-57")),
        ("20 – 57", kb_url("channel", "20-57")),
        ("34.5", gate_line_url(34, 5)),
        ("4/1", kb_url("profile", "4/1")),
        ("6 / 2", kb_url("profile", "6/2")),
        ("65", ""),
        ("34-58", ""),
        ("34.7", ""),
        ("7/1", ""),
    ],
)
def test_numbers_jump_to_their_entry(query, expected):
    assert jump_url(query) == expected


def test_search_page_lists_hits_and_logs_once(client):
    response = client.get(SEARCH, {"q": "  Güç  "})
    html = response.content.decode()
    assert response.status_code == 200
    assert response["X-Robots-Tag"] == "noindex"
    assert kb_url("gate", 34) in html
    assert 'value="Güç"' in html
    logs = list(ActivityLog.objects.all())
    assert [log.event for log in logs] == [EventType.KB_SEARCH]
    assert logs[0].metadata["q"] == "Güç"
    assert logs[0].metadata["jump"] is False
    assert logs[0].metadata["results"] >= 2


def test_number_search_redirects(client):
    response = client.get(SEARCH, {"q": "57-34"})
    assert response.status_code == 302
    assert response["Location"] == kb_url("channel", "34-57")
    assert ActivityLog.objects.get().metadata["jump"] is True


def test_empty_search_shows_the_form_without_logging_a_search(client):
    html = client.get(SEARCH).content.decode()
    assert 'name="q"' in html
    assert not ActivityLog.objects.filter(event=EventType.KB_SEARCH).exists()


def test_no_results_message(client):
    html = client.get(SEARCH, {"q": "zzzyyy"}).content.decode()
    assert "sonuç bulunamadı" in html


def test_long_queries_are_cut(client):
    client.get(SEARCH, {"q": "a" * 500})
    assert len(ActivityLog.objects.get().metadata["q"]) == 100


@override_settings(COSMO_RATE_LIMITS={"kb.search": ("2/m",)})
def test_search_is_rate_limited(client):
    assert client.get(SEARCH, {"q": "güç"}).status_code == 200
    assert client.get(SEARCH, {"q": "34"}).status_code == 302
    assert client.get(SEARCH, {"q": "sakral"}).status_code == 429


def test_search_box_on_index_and_lists(client):
    for url in (reverse("humandesign:kb-index"), reverse("humandesign:kb-gate-list")):
        assert f'action="{SEARCH}"' in client.get(url).content.decode()


# --- sitemap ---------------------------------------------------------------------------------


def test_sitemap_lists_only_published_entries(client):
    m.Center.objects.filter(key="sacral").update(status=KBStatus.PUBLISHED)
    xml = client.get("/sitemap.xml").content.decode()
    assert reverse("humandesign:kb-index") in xml
    assert reverse("humandesign:kb-gate-list") in xml
    assert kb_url("center", "sacral") in xml
    assert kb_url("center", "head") not in xml  # in review: noindex
    assert "/panel/" not in xml
    assert "<lastmod>" in xml


# --- admin -----------------------------------------------------------------------------------


@pytest.fixture
def admin_client(client):
    client.force_login(User.objects.create_superuser("sahip@example.com", "x" * 12))
    return client


def run_action(admin_client, model: str, action: str, pks):
    return admin_client.post(
        reverse(f"admin:humandesign_{model}_changelist"),
        {"action": action, "_selected_action": [str(pk) for pk in pks]},
        follow=True,
    )


def test_publish_action_skips_rows_without_text(admin_client):
    with_text = m.Center.objects.get(key="sacral")
    bare = m.IncarnationCross.objects.get(key="R-1")
    response = run_action(admin_client, "center", "publish", [with_text.pk])
    assert "1 kayıt yayımlandı." in response.content.decode()
    assert m.Center.objects.get(pk=with_text.pk).status == KBStatus.PUBLISHED

    response = run_action(admin_client, "incarnationcross", "publish", [bare.pk])
    assert "Metni olmayan 1 kayıt atlandı." in response.content.decode()
    assert m.IncarnationCross.objects.get(pk=bare.pk).status == KBStatus.DRAFT


def test_review_and_draft_actions(admin_client):
    gate = m.Gate.objects.get(number=1)
    run_action(admin_client, "gate", "mark_draft", [gate.pk])
    assert m.Gate.objects.get(pk=gate.pk).status == KBStatus.DRAFT
    run_action(admin_client, "gate", "mark_review", [gate.pk])
    assert m.Gate.objects.get(pk=gate.pk).status == KBStatus.REVIEW
    line = m.GateLine.objects.get(gate__number=1, line=1)
    run_action(admin_client, "gateline", "mark_review", [line.pk])
    assert m.GateLine.objects.get(pk=line.pk).status == KBStatus.REVIEW
