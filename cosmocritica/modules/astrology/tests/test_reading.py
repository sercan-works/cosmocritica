"""The natal reading: reading-text rows, their seed, and the plain-language chart view."""

from __future__ import annotations

from io import StringIO

import pytest
import yaml
from django.core.management import call_command
from django.urls import reverse

from cosmocritica.charts.models import Chart
from cosmocritica.core.antibot import antibot_data
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.astrology import kb_keys as K
from cosmocritica.modules.astrology import reading
from cosmocritica.modules.astrology.kb_content import coverage, load_data, seed_content
from cosmocritica.modules.astrology.kb_structure import row_for, sync_structure
from cosmocritica.modules.astrology.models import AstroText

NATAL = reverse("astrology:natal-create")


def natal_post(city, **overrides) -> dict:
    data = {
        "name": "Ayşe",
        "birth_date": "1985-06-15",
        "time_accuracy": "exact",
        "birth_time": "14:30",
        "place": city.display_name,
        "city_id": str(city.pk),
        "time_window": "60",
    }
    data.update(overrides)
    return {**data, **antibot_data()}


# --- keys and rows -----------------------------------------------------------------------


def test_catalogue_has_every_combination_once():
    keys = K.all_keys()
    assert len(keys) == len(set(keys)) == 12 + 16 + 12 + 4 + 3 + 15 * 12 + 13 * 12
    assert "in_sign:asc:leo" in keys
    assert "in_house:north_node:7" in keys
    assert "in_house:asc:1" not in keys  # the angles make the houses
    assert "in_sign:south_node:aries" not in keys  # read through the North Node's axis


def test_generated_titles_are_turkish():
    assert row_for("in_sign:sun:aries") == (
        {"kind": "in_sign", "body": "sun", "sign": "aries", "house": None},
        "Güneş · Koç burcunda",
    )
    assert row_for("in_house:north_node:7")[1] == "Kuzey Ay Düğümü · 7. evde"
    assert row_for("house:10")[1] == "10. ev"
    assert row_for("body:mc")[1] == "Tepe noktası"


@pytest.mark.django_db
def test_migrate_creates_and_seeds_every_row():
    assert AstroText.objects.count() == len(K.all_keys())
    assert not AstroText.objects.filter(keynote="").exists()
    assert not AstroText.objects.filter(summary="").exists()
    sun = AstroText.objects.get(key="in_sign:sun:aries")
    assert (sun.title, sun.status) == ("Güneş · Koç burcunda", KBStatus.REVIEW)
    assert sun.keynote == "Cesaretle öne çıkan bir benlik"


@pytest.mark.django_db
def test_sync_and_seed_are_idempotent():
    assert (sync_structure().created, sync_structure().updated) == (0, 0)
    report = seed_content()
    assert (report.updated, report.conflicts, report.errors) == (0, [], [])
    assert report.unchanged == len(K.all_keys())


def test_repo_yaml_covers_the_whole_catalogue():
    data, errors = load_data()
    assert errors == []
    assert set(data) == set(K.all_keys())
    assert all(written == total for written, total in coverage().values())


# --- seeding rules -------------------------------------------------------------------------


def _yaml(directory, name, payload):
    (directory / f"{name}.yaml").write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")


@pytest.mark.django_db
def test_seed_skips_rows_an_editor_changed(tmp_path):
    row = AstroText.objects.get(key="in_house:mars:10")
    row.summary = "Editörün metni."
    row.save()
    _yaml(tmp_path, "mars", {"body": "mars", "houses": {10: {"keynote": "Yeni", "summary": "Yeni metin."}}})
    report = seed_content(data_dir=tmp_path)
    assert report.conflicts == ["in_house:mars:10"]
    row.refresh_from_db()
    assert row.summary == "Editörün metni."

    forced = seed_content(data_dir=tmp_path, force=True)
    assert forced.updated == 1
    row.refresh_from_db()
    assert (row.keynote, row.summary) == ("Yeni", "Yeni metin.")


@pytest.mark.django_db
def test_seed_reports_unknown_keys_and_fields(tmp_path):
    _yaml(tmp_path, "basics", {"signs": {"ophiuchus": {"keynote": "x"}}, "houses": {1: {"motto": "x"}}})
    report = seed_content(data_dir=tmp_path)
    assert "sign:ophiuchus: böyle bir anahtar yok" in report.errors
    assert "house:1: bilinmeyen alan “motto”" in report.errors


@pytest.mark.django_db
def test_seed_command_reports_coverage():
    out = StringIO()
    call_command("seed_astro_kb", "--coverage", stdout=out)
    assert "in_sign     180/180" in out.getvalue()


# --- the reading -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_drafts_are_not_shown_and_fall_back_to_the_sign(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    chart = Chart.objects.get()
    AstroText.objects.filter(key="in_sign:sun:gemini").update(status=KBStatus.DRAFT)
    html = client.get(chart.get_absolute_url()).content.decode()
    assert "Meraklı ve hareketli bir zihin" not in html  # Sun in Gemini (a draft now)
    assert AstroText.objects.get(key="sign:gemini").keynote in html  # Gemini's own text instead


@pytest.mark.django_db
def test_review_note_goes_once_everything_is_published(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    url = Chart.objects.get().get_absolute_url()
    note = "uzman incelemesinden geçiyor"
    assert note in client.get(url).content.decode()
    AstroText.objects.update(status=KBStatus.PUBLISHED)
    assert note not in client.get(url).content.decode()


@pytest.mark.django_db
def test_reading_context_for_a_known_birth_time(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    member = Chart.objects.get().members.select_related("person").get()
    context = reading.reading_context(member, member.person.natal)
    sun = context["planet_groups"][0]["cards"][0]
    assert (sun["key"], sun["sign"]) == ("sun", "İkizler")
    assert sun["sign_text"].keynote == "Meraklı ve hareketli bir zihin"
    assert sun["house_text"].keynote == AstroText.objects.get(key=f"in_house:sun:{sun['house']}").keynote
    assert [g["title"] for g in context["planet_groups"]] == [
        "Kişisel gezegenler",
        "Sosyal gezegenler",
        "Kuşak gezegenleri",
    ]
    assert [c["key"] for c in context["angle_cards"]] == ["asc", "mc"]
    nodes = context["nodes"]
    assert (nodes["north"]["house"] - nodes["south"]["house"]) % 12 == 6
    assert nodes["sign_text"]
    assert nodes["house_text"]
    assert len(context["houses"]) == 12
    placed = sum(len(h["bodies"]) for h in context["houses"])
    assert placed == 13  # ten planets, the North Node, Chiron and Lilith
    assert [s["id"] for s in context["sections"]] == [
        "ozet",
        "gezegenler",
        "yukselen",
        "dugumler",
        "kiron-lilith",
        "evler",
        "denge",
    ]
    assert context["balance"]["element_leaders"]


def test_badges_speak_plainly():
    reader = reading.Reader({"bodies": {}}, {}, {})
    assert reader.badges("venus", {"dignities": ["domicile"], "retrograde": True}) == [
        "Kendi burcunda: rahat ve güçlü",
        "Geri hareket: daha içe dönük işler",
    ]
    assert reader.badges("north_node", {"dignities": [], "retrograde": True}) == []


def test_changing_attributes_read_as_shares():
    changing = reading._changing(
        {
            "attributes": {
                "sign:moon": [{"value": "taurus", "share": 0.6}, {"value": "gemini", "share": 0.4}],
                "house:sun": [{"value": 9, "share": 1.0}],
            }
        }
    )
    assert changing == {"sign:moon": "Boğa %60 · İkizler %40"}
