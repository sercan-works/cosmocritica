"""Tarot knowledge base: rows follow the engine, YAML texts seed without overwriting editors."""

from __future__ import annotations

import textwrap

import pytest
from django.core.management import call_command
from django.urls import reverse

from cosmocritica.core.registry import registry
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.tarot import kb_keys as K
from cosmocritica.modules.tarot.kb_content import (
    CARD_YAML_FIELDS,
    TEXT_YAML_FIELDS,
    coverage,
    load_data,
    seed_content,
    validate,
)
from cosmocritica.modules.tarot.kb_structure import sync_structure
from cosmocritica.modules.tarot.models import TarotCard, TarotText

pytestmark = pytest.mark.django_db

READINGS = 78 * 3 * 2


def test_key_catalogue_sizes():
    keys = K.text_keys()
    assert len(keys) == len(set(keys)) == READINGS + 4 + 19 + 18
    assert len(K.card_keys()) == 78


def test_structure_creates_every_row_once():
    sync_structure()  # migrate already ran it once
    assert TarotCard.objects.count() == 78
    assert TarotText.objects.count() == len(K.text_keys())
    assert str(sync_structure()) == "değişiklik yok"


def test_titles_and_slugs():
    sync_structure()
    fool = TarotCard.objects.get(key="major-00")
    assert (fool.title, fool.slug, fool.arcana, fool.astro) == ("Deli", "deli", "major", "element:air")
    ace = TarotCard.objects.get(key="cups-01")
    assert (ace.title, ace.slug, ace.suit, ace.number) == ("Kupa Ası", "kupa-asi", "cups", 1)
    assert fool.get_absolute_url() == "/tarot/kartlar/deli/"
    assert TarotCard.objects.get(key="pentacles-14").title == "Tılsım Kralı"
    slugs = list(TarotCard.objects.values_list("slug", flat=True))
    assert len(slugs) == len(set(slugs))
    reading = TarotText.objects.get(key=K.reading_key("cups-01", "love", "reversed"))
    assert reading.title == "Kupa Ası · Aşk ve ilişkiler · Ters"
    assert (reading.kind, reading.card, reading.topic, reading.orientation) == (
        "reading",
        "cups-01",
        "love",
        "reversed",
    )
    position = TarotText.objects.get(key=K.position_key("celtic", "challenge"))
    assert (position.title, position.spread, position.position) == (
        "Kelt Haçı · Engel",
        "celtic",
        "challenge",
    )
    assert TarotText.objects.get(key=K.pattern_key("suit:cups")).title == "Desen · Kupalar baskın"
    assert TarotText.objects.get(key=K.pattern_key("rank:01")).title == "Desen · Aslar tekrar ediyor"


def test_structure_repairs_changed_structural_columns():
    sync_structure()
    TarotCard.objects.filter(key="major-08").update(astro="sign:cancer")
    assert str(sync_structure()) == "yeni 0, güncellenen 1"
    assert TarotCard.objects.get(key="major-08").astro == "sign:leo"


# --- seeding -----------------------------------------------------------------------------

SAMPLE = """\
status: review
cards:
  major-00:
    keynote: Yeni bir yolun ilk adımı
    summary: Bilinmeze güvenle adım atmak.
    body: |
      Uçurumun kenarında yürüyen genç.
    upright_keywords: [Başlangıç, Cesaret]
    reversed_keywords: [Düşüncesizlik]
    readings:
      love:
        upright: {keynote: Hafif bir başlangıç, summary: Kalbinizi açmaya hazırsınız.}
spreads:
  three: {keynote: Bir konunun akışı, summary: Geçmişten geleceğe.}
positions:
  three:
    past: {keynote: Nereden geldiniz, summary: Bugünü hazırlayanlar.}
patterns:
  "suit:cups": {keynote: Duygular önde, summary: Kalp konuşuyor.}
"""


@pytest.fixture
def data_dir(tmp_path):
    sync_structure()
    (tmp_path / "sample.yaml").write_text(SAMPLE, encoding="utf-8")
    return tmp_path


def test_seed_writes_texts_and_lists(data_dir):
    report = seed_content(data_dir=data_dir)
    assert not report.errors, report.errors
    assert report.updated == 5
    fool = TarotCard.objects.get(key="major-00")
    assert fool.keynote == "Yeni bir yolun ilk adımı"
    assert fool.body_md == "Uçurumun kenarında yürüyen genç."
    assert fool.upright_keyword_list == ["Başlangıç", "Cesaret"]
    assert fool.reversed_keyword_list == ["Düşüncesizlik"]
    assert fool.status == KBStatus.REVIEW
    love = TarotText.objects.get(key=K.reading_key("major-00", "love", "upright"))
    assert love.summary == "Kalbinizi açmaya hazırsınız."
    assert TarotText.objects.get(key=K.pattern_key("suit:cups")).keynote == "Duygular önde"


def test_second_seed_changes_nothing(data_dir):
    seed_content(data_dir=data_dir)
    report = seed_content(data_dir=data_dir)
    assert (report.updated, report.unchanged) == (0, 5)


def test_editor_changes_are_kept_unless_forced(data_dir):
    seed_content(data_dir=data_dir)
    fool = TarotCard.objects.get(key="major-00")
    fool.keynote = fool.keynote_tr = "Editörün cümlesi"
    fool.save()
    report = seed_content(data_dir=data_dir)
    assert report.conflicts == ["major-00"]
    assert TarotCard.objects.get(key="major-00").keynote == "Editörün cümlesi"
    seed_content(data_dir=data_dir, force=True)
    assert TarotCard.objects.get(key="major-00").keynote == "Yeni bir yolun ilk adımı"


def test_status_is_only_set_with_the_first_text(data_dir):
    seed_content(data_dir=data_dir)
    TarotCard.objects.filter(key="major-00").update(status=KBStatus.PUBLISHED)
    seed_content(data_dir=data_dir)
    assert TarotCard.objects.get(key="major-00").status == KBStatus.PUBLISHED


def test_invalid_entries_are_reported(tmp_path):
    sync_structure()
    (tmp_path / "bad.yaml").write_text(
        textwrap.dedent(
            """\
            cards:
              major-99: {keynote: x, summary: y}
              major-01: {keynote: x, summary: y, colour: red}
              major-02: {keynote: [x], summary: y}
            patterns:
              "suit:stars": {keynote: x, summary: y}
            """
        ),
        encoding="utf-8",
    )
    errors = seed_content(data_dir=tmp_path).errors
    assert "major-99: böyle bir anahtar yok" in errors
    assert "major-01: bilinmeyen alan “colour”" in errors
    assert "major-02: “keynote” metin olmalı" in errors
    assert "pattern:suit:stars: böyle bir anahtar yok" in errors


def test_coverage_counts_written_entries(data_dir):
    result = coverage(data_dir)
    assert result["card"] == (1, 78)
    assert result["reading"] == (1, READINGS)
    assert result["spread"] == (1, 4)
    assert result["position"] == (1, 19)
    assert result["pattern"] == (1, 18)


def test_shipped_texts_are_valid_and_complete():
    data = load_data()
    assert data.errors == []
    for key, values in data.cards.items():
        assert validate(key, values, set(K.card_keys()), CARD_YAML_FIELDS) == []
        assert values["body"].count("## ") == 3, key
    for key, values in data.texts.items():
        assert validate(key, values, set(K.text_keys()), TEXT_YAML_FIELDS) == []
    assert coverage() == {
        "card": (78, 78),
        "reading": (READINGS, READINGS),
        "spread": (4, 4),
        "position": (19, 19),
        "pattern": (18, 18),
    }


def test_shipped_texts_seed_every_row():
    assert seed_content().errors == []
    assert TarotCard.objects.exclude(keynote="").count() == 78
    assert TarotText.objects.exclude(keynote="").count() == len(K.text_keys())
    assert seed_content().updated == 0


def test_seed_command_runs(data_dir, capsys):
    call_command("seed_tarot_kb")
    assert "Yapı:" in capsys.readouterr().out
    call_command("seed_tarot_kb", "--coverage")
    assert "card" in capsys.readouterr().out


# --- module wiring -----------------------------------------------------------------------


def test_module_registers_four_kinds_without_people():
    descriptor = registry.get("tarot")
    assert [k.key for k in descriptor.chart_kinds] == ["daily", "three", "celtic", "relationship"]
    assert all((k.min_people, k.max_people) == (0, 0) for k in descriptor.chart_kinds)


def test_index_page(client):
    assert reverse("tarot:index") == "/tarot/"
    response = client.get("/tarot/")
    assert response.status_code == 200
    assert "Tarot" in response.content.decode()
