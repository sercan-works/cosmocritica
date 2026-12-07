"""Knowledge-base structure, pages and admin."""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.humandesign import labels as L
from cosmocritica.modules.humandesign import models as m
from cosmocritica.modules.humandesign.kb_sections import SECTIONS, gate_line_url, kb_url
from cosmocritica.modules.humandesign.kb_structure import sync_structure

pytestmark = pytest.mark.django_db


def test_structure_is_created_by_migrate():
    assert m.Center.objects.count() == 9
    assert m.Gate.objects.count() == 64
    assert m.GateLine.objects.count() == 64 * 6
    assert m.Channel.objects.count() == 36
    assert m.HDType.objects.count() == 5
    assert m.Authority.objects.count() == 8
    assert m.Profile.objects.count() == 12
    assert m.LineArchetype.objects.count() == 6
    assert m.Planet.objects.count() == 13
    assert m.IncarnationCross.objects.count() == 192
    assert m.Variable.objects.count() == 6
    assert m.VariableOption.objects.count() == 36
    assert m.Circuit.objects.filter(is_group=True).count() == 4
    assert m.Circuit.objects.filter(is_group=False).count() == 6
    gates_per_center = {c.key: c.gates.count() for c in m.Center.objects.all()}
    assert gates_per_center == {
        "head": 3, "ajna": 6, "throat": 11, "g": 8, "heart": 4,
        "spleen": 7, "solar_plexus": 7, "sacral": 9, "root": 9,
    }  # fmt: skip


def test_sync_is_idempotent_and_keeps_editor_text():
    gate = m.Gate.objects.get(number=34)
    gate.title = "Güç"
    gate.body_md = "Editörün metni."
    gate.save()
    report = sync_structure()
    assert not report.changed
    gate.refresh_from_db()
    assert (gate.title, gate.body_md) == ("Güç", "Editörün metni.")


def test_sync_repairs_structural_drift():
    m.Gate.objects.filter(number=34).update(wheel_index=0)
    report = sync_structure()
    assert report.updated["gate"] == 1
    assert m.Gate.objects.get(number=34).wheel_index != 0


def test_integration_is_one_circuit_page_for_group_and_circuit():
    channel = m.Channel.objects.get(key="20-34")
    assert channel.circuit.key == "integration"
    assert channel.circuit.is_group


def test_kb_urls_are_built_without_queries(django_assert_num_queries):
    with django_assert_num_queries(0):
        assert kb_url("type", "manifesting_generator").endswith("/tipler/manifeste-eden-jenerator/")
        assert kb_url("profile", "4/1").endswith("/profiller/4-1/")
        assert kb_url("cross", "J-1").endswith("/enkarnasyon-haclari/jxt-1/")
        assert gate_line_url(34, 5).endswith("/kapilar/34/#cizgi-5")
        assert kb_url("type", "unknown") == ""


@pytest.mark.parametrize("section", sorted(SECTIONS))
def test_every_section_list_and_entry_page(client, section):
    spec = SECTIONS[section]
    assert client.get(reverse(f"humandesign:kb-{section}-list")).status_code == 200
    entry = spec.model.objects.order_by("?").first()
    response = client.get(entry.get_absolute_url())
    assert response.status_code == 200
    assert entry.title in response.content.decode()


def test_index_lists_every_section(client):
    html = client.get(reverse("humandesign:kb-index")).content.decode()
    for key in SECTIONS:
        assert reverse(f"humandesign:kb-{key}-list") in html


def test_gate_page_has_line_anchors_and_related_channels(client):
    html = client.get(reverse("humandesign:kb-gate", args=["34"])).content.decode()
    for line in range(1, 7):
        assert f'id="cizgi-{line}"' in html
    for channel in ("10-34", "20-34", "34-57"):
        assert reverse("humandesign:kb-channel", args=[channel]) in html


def test_type_page_has_strategy_anchors(client):
    html = client.get(kb_url("type", "generator")).content.decode()
    for anchor in ("strateji", "imza", "benlik-disi"):
        assert f'id="{anchor}"' in html
    assert str(L.STRATEGIES["respond"]) in html


def test_unknown_slug_is_404(client):
    assert client.get(reverse("humandesign:kb-gate", args=["65"])).status_code == 404


def test_draft_pages_are_noindex_published_are_not(client):
    url = kb_url("cross", "R-1")
    draft = client.get(url)
    assert draft["X-Robots-Tag"] == "noindex"
    assert "hazırlanıyor" in draft.content.decode()
    m.IncarnationCross.objects.filter(key="R-1").update(status=KBStatus.PUBLISHED, body_md_tr="Bilmece.")
    published = client.get(url)
    assert "X-Robots-Tag" not in published
    html = published.content.decode()
    assert "Bilmece." in html
    assert "uzman incelemesinden" not in html


def test_kb_markdown_is_sanitised(client):
    m.Center.objects.filter(key="head").update(
        body_md="<script>alert(1)</script>\n\n[x](javascript:alert(1)) **kalın**"
    )
    html = client.get(kb_url("center", "head")).content.decode()
    assert "<script>alert" not in html
    assert 'href="javascript' not in html
    assert "<strong>kalın</strong>" in html


def test_kb_view_is_logged_once(client):
    client.get(kb_url("authority", "emotional"))
    logs = ActivityLog.objects.all()
    assert [log.event for log in logs] == [EventType.KB_VIEWED]
    assert logs[0].object_key == "emotional"


def test_seed_command_reports_no_changes():
    from io import StringIO

    out = StringIO()
    call_command("seed_hd_kb", stdout=out)
    assert "değişiklik yok" in out.getvalue()


@pytest.fixture
def admin_client(client):
    client.force_login(User.objects.create_superuser("sahip@example.com", "x" * 12))
    return client


@pytest.mark.parametrize(
    "name",
    [
        "gate",
        "gateline",
        "channel",
        "center",
        "hdtype",
        "incarnationcross",
        "variable",
        "persondesign",
        "designrevision",
    ],
)
def test_admin_changelists_render(admin_client, name):
    assert admin_client.get(reverse(f"admin:humandesign_{name}_changelist")).status_code == 200


def test_admin_can_edit_gate_texts_but_not_add(admin_client):
    gate = m.Gate.objects.get(number=1)
    response = admin_client.get(reverse("admin:humandesign_gate_change", args=[gate.pk]))
    assert response.status_code == 200
    assert 'name="title_tr"' in response.content.decode()
    assert admin_client.get(reverse("admin:humandesign_gate_add")).status_code == 403
