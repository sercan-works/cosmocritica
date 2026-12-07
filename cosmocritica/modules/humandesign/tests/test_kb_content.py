"""Original knowledge-base texts: kb_data/*.yaml → database without overwriting editors."""

from __future__ import annotations

from io import StringIO

import pytest
import yaml
from django.core.management import CommandError, call_command

from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.humandesign import labels as L
from cosmocritica.modules.humandesign import models as m
from cosmocritica.modules.humandesign.kb_content import load_data, seed_content
from cosmocritica.modules.humandesign.kb_sections import SECTIONS, kb_url

pytestmark = pytest.mark.django_db


def write(directory, section, entries, *, status=None):
    data = {"section": section, "entries": entries}
    if status:
        data["status"] = status
    (directory / f"{section}.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return directory


# --- the repository's own data -------------------------------------------------------------


def test_every_data_file_names_a_section():
    sections = {data.section for data in load_data()}
    assert sections <= set(SECTIONS)
    assert {"center", "type", "authority", "profile", "channel", "gate", "glossary"} <= sections


def test_repo_texts_are_seeded_by_migrate():
    sacral = m.Center.objects.get(key="sacral")
    assert sacral.keynote
    assert sacral.body_md
    assert sacral.status == KBStatus.REVIEW
    gate = m.Gate.objects.get(number=29)
    assert (gate.title, gate.iching_name) == ("29. Kapı · Azim", "Uçurum")
    assert m.Channel.objects.get(key="34-57").title == "34-57 · Güç"
    assert not m.Gate.objects.filter(keynote="").exists()
    assert not m.Channel.objects.filter(summary="").exists()


def test_crosses_get_turkish_titles():
    cross = m.IncarnationCross.objects.select_related("family").get(key="R-1")
    assert cross.title == L.cross_title(cross.angle, cross.family.source_name, cross.number)
    assert cross.title.startswith(str(L.CROSS_ANGLES[cross.angle]))
    assert not m.IncarnationCross.objects.filter(title__contains="The ").exists()


def test_second_seed_changes_nothing():
    report = seed_content()
    assert (report.changed, report.conflicts, report.errors) == (False, [], [])
    assert str(report) == "değişiklik yok"


def test_validate_command_accepts_repo_data():
    out = StringIO()
    call_command("validate_kb_data", stdout=out)
    assert "YAML dosyaları geçerli." in out.getvalue()
    assert "gate-lines" in out.getvalue()


def test_validate_strict_fails_while_texts_are_missing():
    with pytest.raises(CommandError, match="metni eksik"):
        call_command("validate_kb_data", "--strict", stdout=StringIO())


def test_review_pages_show_text_with_a_note_and_stay_noindex(client):
    response = client.get(kb_url("center", "sacral"))
    html = response.content.decode()
    assert response["X-Robots-Tag"] == "noindex"
    assert m.Center.objects.get(key="sacral").keynote in html
    assert "uzman incelemesinden" in html


# --- ownership of the text -------------------------------------------------------------------


def test_new_yaml_text_updates_a_seeded_row_but_not_its_status(tmp_path):
    write(tmp_path, "center", {"sacral": {"keynote": "Yeni anahtar", "status": "published"}})
    report = seed_content(data_dir=tmp_path)
    assert report.updated["center"] == 1
    sacral = m.Center.objects.get(key="sacral")
    assert sacral.keynote == "Yeni anahtar"
    assert sacral.status == KBStatus.REVIEW  # already had text: the status is the editors'
    assert not seed_content(data_dir=tmp_path).changed


def test_editor_text_is_skipped_until_forced(tmp_path):
    m.Center.objects.filter(key="sacral").update(keynote_tr="Editörün cümlesi")
    write(tmp_path, "center", {"sacral": {"keynote": "Yeni anahtar"}})

    report = seed_content(data_dir=tmp_path)
    assert report.conflicts == ["center:sacral"]
    assert "editörün değiştirdiği için atlanan 1" in str(report)
    assert m.Center.objects.get(key="sacral").keynote == "Editörün cümlesi"

    assert seed_content(data_dir=tmp_path, force=True).updated["center"] == 1
    assert m.Center.objects.get(key="sacral").keynote == "Yeni anahtar"


def test_text_on_a_never_seeded_row_counts_as_the_editors(tmp_path):
    m.Gate.objects.filter(number=1).update(source_hash="", body_md_tr="Editörün metni.")
    write(tmp_path, "gate", {1: {"body_md": "Seed metni."}})
    assert seed_content(data_dir=tmp_path).conflicts == ["gate:1"]
    assert m.Gate.objects.get(number=1).body_md == "Editörün metni."


def test_status_comes_with_the_first_real_text_only(tmp_path):
    cross = m.IncarnationCross.objects.get(key="R-1")
    assert (cross.status, bool(cross.source_hash)) == (KBStatus.DRAFT, True)  # generated title only

    write(tmp_path, "cross", {"R-1": {"keynote": "Bilmecenin haçı"}}, status="review")
    seed_content(data_dir=tmp_path)
    assert m.IncarnationCross.objects.get(key="R-1").status == KBStatus.REVIEW

    m.IncarnationCross.objects.filter(key="R-1").update(status=KBStatus.PUBLISHED)
    write(tmp_path, "cross", {"R-1": {"keynote": "Bilmecenin haçı", "summary": "Özet."}}, status="review")
    assert seed_content(data_dir=tmp_path).updated["cross"] == 1
    cross = m.IncarnationCross.objects.get(key="R-1")
    assert (cross.summary, cross.status) == ("Özet.", KBStatus.PUBLISHED)


def test_gate_lines_and_variable_options_are_seeded(tmp_path):
    write(tmp_path, "gate", {34: {"lines": {1: {"keynote": "Zorbalık değil güç"}, 7: {"keynote": "?"}}}})
    write(tmp_path, "variable", {"motivation": {"options": {"hope": {"summary": "Umut özeti."}}}})
    report = seed_content(data_dir=tmp_path)
    line = m.GateLine.objects.get(gate__number=34, line=1)
    assert (line.keynote, line.status) == ("Zorbalık değil güç", KBStatus.REVIEW)
    option = m.VariableOption.objects.get(variable__key="motivation", key="hope")
    assert option.summary == "Umut özeti."
    assert report.errors == ["gate:34/lines:7: böyle bir kayıt yok"]


def test_bad_data_is_reported_and_not_written(tmp_path):
    write(tmp_path, "nope", {"x": {"title": "?"}})
    write(
        tmp_path,
        "center",
        {
            "pluto": {"keynote": "?"},
            "head": {"keynote": "Baş", "colour": "mor"},
            "ajna": {"keynote": "Ajna", "status": "final"},
            "throat": {"keynote": 5},
        },
    )
    before = dict(m.Center.objects.values_list("key", "keynote"))
    errors = seed_content(data_dir=tmp_path).errors
    assert "nope.yaml: bilinmeyen bölüm “nope”" in errors
    assert "center:pluto: böyle bir kayıt yok" in errors
    assert "center:head: bilinmeyen alan “colour”" in errors
    assert "center:ajna: geçersiz durum “final”" in errors
    assert "center:throat: “keynote” metin olmalı" in errors
    assert dict(m.Center.objects.values_list("key", "keynote")) == before


def test_seed_command_lists_conflicts():
    m.Center.objects.filter(key="sacral").update(keynote_tr="Editörün cümlesi")
    out = StringIO()
    call_command("seed_hd_kb", stdout=out)
    assert "atlandı (admin'de değiştirilmiş): center:sacral" in out.getvalue()
    call_command("seed_hd_kb", "--force", stdout=StringIO())
    assert m.Center.objects.get(key="sacral").keynote != "Editörün cümlesi"
