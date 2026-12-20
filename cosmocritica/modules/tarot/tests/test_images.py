"""Card faces and the reading page's reveal: every card has a committed image, first looks turn over."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from django.conf import settings

from cosmocritica.core.antibot import antibot_data
from cosmocritica.modules.tarot.engine import CARD_KEYS

ROOT = Path(settings.BASE_DIR)
TOOL = ROOT / "tools" / "fetch_tarot_images.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("fetch_tarot_images", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tool_and_manifest_cover_the_deck():
    tool = load_tool()
    assert tool.card_keys() == list(CARD_KEYS)
    assert tool.commons_file("major-08") == "RWS Tarot 08 Strength.jpg"
    assert tool.commons_file("pentacles-14") == "Pents14.jpg"
    pins = json.loads((ROOT / "tools" / "data" / "tarot_images.json").read_text())
    assert list(pins) == list(CARD_KEYS)
    assert all(len(digest) == 64 for digest in pins.values())


@pytest.mark.parametrize("key", CARD_KEYS)
def test_every_card_has_a_face(key):
    image = ROOT / "static" / "img" / "tarot" / f"{key}.webp"
    assert image.read_bytes()[8:12] == b"WEBP"


@pytest.mark.django_db
def test_first_look_turns_the_cards_over(client):
    response = client.post("/tarot/uc-kart/", {"topic": "general", "picks": "1,2,3", **antibot_data()})
    url = response["Location"]
    first = client.get(url).content.decode()
    assert "data-reveal" in first
    assert first.count("is-face-down") == 3
    assert 'classList.add("js")' in first
    assert 'nonce="' in first
    assert "img/tarot/" in first
    assert ".webp" in first
    assert 'href="#tarot-back"' in first
    again = client.get(url).content.decode()
    assert "data-reveal" not in again
    assert "is-face-down" not in again


@pytest.mark.django_db
def test_form_page_has_the_deck(client):
    html = client.get("/tarot/kelt-haci/").content.decode()
    assert 'data-tarot-deck data-count="10"' in html
    assert 'id="tarot-back"' in html
    assert 'name="picks"' in html
