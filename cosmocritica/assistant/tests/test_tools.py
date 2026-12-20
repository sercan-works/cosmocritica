"""Assistant tools: they run our own engines, see only the asking account's people, and fail politely."""

from __future__ import annotations

import json

import pytest

from cosmocritica.assistant import texts, tools
from cosmocritica.charts.models import Person
from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.astrology.models import AstroText, PersonNatal
from cosmocritica.modules.humandesign.models import PersonDesign

from .conftest import make_person

pytestmark = pytest.mark.django_db

IZMIR = 311046


def run(user, name, data):
    output, is_error = tools.run(name, data, tools.Context.for_user(user))
    return json.loads(output), is_error


def birth(**extra):
    return {"birth_date": "1990-05-12", "birth_time": "14:30", "city_id": IZMIR, "name": "Deneme", **extra}


# --- definitions ---------------------------------------------------------------------------


def test_definitions_are_fixed_and_stream_eagerly():
    defs = tools.definitions()
    assert [d["name"] for d in defs] == [t.name for t in tools.TOOLS]
    assert len({d["name"] for d in defs}) == len(defs)
    assert defs == tools.definitions()  # same bytes every request: part of the cached prefix
    for d in defs:
        assert d["eager_input_streaming"] is True
        schema = d["input_schema"]
        assert schema["type"] == "object"
        assert set(schema["required"]) <= set(schema["properties"])


def test_unknown_tool_and_bad_input_are_errors(member):
    assert run(member, "nope", {})[1] is True
    data, is_error = run(member, "astrology_natal_chart", {"subject": {"birth_date": "1990-05-12"}})
    assert is_error
    assert data["error"] == "Geçersiz girdi"
    data, is_error = run(member, "find_city", "izmir")
    assert is_error
    assert "INVALID_JSON" in data


# --- people --------------------------------------------------------------------------------


def test_list_people_shows_only_own_living_people(member, stranger, ayse, can):
    make_person(stranger, name="Yabancı")
    gone = make_person(member, name="Silinen")
    Person.objects.filter(pk=gone.pk).update(deleted_at="2026-01-01T00:00Z")
    data, is_error = run(member, "list_people", {})
    assert not is_error
    assert [p["name"] for p in data["people"]] == ["Ayşe", "Can"]  # self first
    assert data["people"][0]["person_id"] == str(ayse.public_id)
    assert data["people"][0]["self"] is True
    assert [p["name"] for p in run(member, "list_people", {"query": "ca"})[0]["people"]] == ["Can"]


def test_another_accounts_person_is_not_found(member, stranger, cities):
    other = make_person(stranger, name="Yabancı", city=cities["izmir"])
    data, is_error = run(member, "astrology_natal_chart", {"subject": {"person_id": str(other.public_id)}})
    assert is_error
    assert "list_people" in data["error"]
    assert not PersonNatal.objects.exists()


def test_find_city(member, cities):
    data, is_error = run(member, "find_city", {"query": "izmir"})
    assert not is_error
    assert data["cities"][0] == {
        "city_id": IZMIR,
        "name": "İzmir, Türkiye",
        "timezone": "Europe/Istanbul",
        "population": 2_500_000,
    }


# --- astrology -----------------------------------------------------------------------------


def test_natal_chart_of_a_saved_person_uses_the_stored_chart(member, ayse):
    data, is_error = run(member, "astrology_natal_chart", {"subject": {"person_id": str(ayse.public_id)}})
    assert not is_error
    assert data["person"] == "Ayşe"
    assert set(data["big_three"]) == {"sun", "moon", "rising"}
    assert data["big_three"]["sun"] == "İkizler"  # 15 June 1985
    assert len(data["houses"]) == 12
    assert {p["key"] for p in data["points"]} >= {"sun", "moon", "north_node", "chiron", "lilith"}
    assert "lat" not in json.dumps(data)  # no coordinates leave the site
    assert PersonNatal.objects.filter(person=ayse).exists()


def test_natal_chart_from_birth_data_is_not_stored(member, cities):
    data, is_error = run(member, "astrology_natal_chart", {"subject": birth()})
    assert not is_error
    assert data["person"] == "Deneme"
    assert data["big_three"] == {"sun": "Boğa", "moon": "Yay", "rising": "Başak"}
    assert not Person.objects.exists()
    assert not PersonNatal.objects.exists()


def test_unknown_birth_time_leaves_out_houses_and_says_so(member, cities):
    data, _ = run(member, "astrology_natal_chart", {"subject": birth(time_accuracy="unknown")})
    assert "houses" not in data
    assert data["big_three"]["rising"] == "bilinmiyor"
    assert "bilinmiyor" in data["time"]
    assert "birth_time" not in data


def test_missing_city_and_dst_gap_are_explained(member, cities):
    data, is_error = run(member, "astrology_natal_chart", {"subject": birth(city_id=1)})
    assert is_error
    assert "find_city" in data["error"]
    data, is_error = run(
        member, "astrology_natal_chart", {"subject": birth(birth_date="2016-03-27", birth_time="03:30")}
    )
    assert is_error
    assert "yaşanmamış" in data["error"]


def test_transits_on_a_day(member, ayse):
    data, is_error = run(
        member, "astrology_transits", {"subject": {"person_id": str(ayse.public_id)}, "date": "2027-01-15"}
    )
    assert not is_error
    assert data["moment"] == "2027-01-15 12:00"
    assert len(data["sky"]) == 14
    assert data["transit_aspects"]
    assert all(line.startswith("transit ") for line in data["transit_aspects"])
    data, is_error = run(
        member, "astrology_transits", {"subject": {"person_id": str(ayse.public_id)}, "date": "2150-01-01"}
    )
    assert is_error
    assert "1900" in data["error"]


def test_synastry(member, ayse, can):
    data, is_error = run(
        member,
        "astrology_synastry",
        {"first": {"person_id": str(ayse.public_id)}, "second": {"person_id": str(can.public_id)}},
    )
    assert not is_error
    assert [p["person"] for p in data["people"]] == ["Ayşe", "Can"]
    assert 0 <= data["harmony"]["harmony_pct"] <= 100
    assert data["aspects"][0].startswith("Ayşe ")
    assert any("evinde" in line for line in data["house_overlays"])


# --- Human Design --------------------------------------------------------------------------


def test_human_design_chart(member, ayse):
    data, is_error = run(member, "human_design_chart", {"subject": {"person_id": str(ayse.public_id)}})
    assert not is_error
    assert data["type_key"] in {"manifestor", "generator", "manifesting_generator", "projector", "reflector"}
    assert len(data["centers"]) == 9
    assert set(data["activations"]) == {"personality", "design"}
    assert data["activations"]["personality"]["Güneş"].count(".") == 1  # gate.line
    assert PersonDesign.objects.filter(person=ayse).exists()


def test_human_design_transit_alone_and_with_a_person(member, ayse):
    data, is_error = run(member, "human_design_transit", {"date": "2027-01-15"})
    assert not is_error
    assert len(data["activations"]) == 13
    assert "person" not in data
    data, is_error = run(member, "human_design_transit", {"subject": {"person_id": str(ayse.public_id)}})
    assert not is_error
    assert data["person"] == "Ayşe"
    assert "connections" in data


def test_human_design_group_composite_and_penta(member, ayse, can, cities):
    pair = [{"person_id": str(ayse.public_id)}, {"person_id": str(can.public_id)}]
    data, is_error = run(member, "human_design_group", {"subjects": pair})
    assert not is_error
    assert data["kind"].startswith("kompozit")
    data, is_error = run(member, "human_design_group", {"subjects": [*pair, birth()]})
    assert not is_error
    assert data["kind"].startswith("penta (3")
    assert run(member, "human_design_group", {"subjects": pair[:1]})[1] is True


# --- site texts ----------------------------------------------------------------------------


def test_read_site_texts_returns_ready_texts_only(member):
    AstroText.objects.filter(key="in_sign:sun:taurus").update(
        keynote="Sakin ve kararlı", summary="Boğa Güneşi…", status=KBStatus.REVIEW
    )
    AstroText.objects.filter(key="in_sign:moon:aries").update(keynote="Taslak", status=KBStatus.DRAFT)
    data, is_error = run(
        member,
        "read_site_texts",
        {
            "keys": [
                "astro:in_sign:sun:taurus",
                "astro:in_sign:moon:aries",
                "hd:nope:1",
                "astro:in_sign:sun:taurus",
            ]
        },
    )
    assert not is_error
    first, draft, unknown = data["texts"]  # duplicates are read once
    assert first["keynote"] == "Sakin ve kararlı"
    assert first["status"] == "editör incelemesinde"
    assert "error" in draft
    assert "error" in unknown
    assert run(member, "read_site_texts", {"keys": ["x"] * (texts.MAX_KEYS + 1)})[1] is True
