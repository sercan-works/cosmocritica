"""The synastry reading: named messages, area scores and the reading page."""

from __future__ import annotations

import re

import pytest
from django.urls import reverse

from cosmocritica.charts.models import Chart
from cosmocritica.modules.astrology import kb_keys as K
from cosmocritica.modules.astrology import named
from cosmocritica.modules.astrology.kb_content import load_data, validate
from cosmocritica.modules.astrology.reading import Text
from cosmocritica.modules.astrology.synastry_reading import MessageBuilder, effect, split, standouts

from .test_transit_synastry import COUPLE, legal, pair_post  # noqa: F401 - fixture

SYNASTRY = reverse("astrology:synastry-create")


def aspect(a, b, kind, orb=1.0):
    return {"a": a, "b": b, "aspect": kind, "orb": orb, "major": True}


def contact(a, b, kind, harmony=1.0, tension=0.0, orb=1.0):
    return {
        "aspect": aspect(a, b, kind, orb),
        "weight": harmony + tension,
        "harmony": harmony,
        "tension": tension,
        "areas": ["moods", "love"],
    }


# --- placeholders ----------------------------------------------------------------------


def test_fill_inflects_each_name():
    names = {"a": "Ayşe", "b": "Mehmet"}
    assert named.fill("{b}, {a:nin} duygularına {a:e} uygun biçimde karşılık verir", names) == (
        "Mehmet, Ayşe’nin duygularına Ayşe’ye uygun biçimde karşılık verir"
    )
    assert named.fill("{c} ve {a:x} olduğu gibi kalır", names) == "{c} ve {a:x} olduğu gibi kalır"


def test_problems_flags_bad_and_unexpected_placeholders():
    assert named.problems("{a:nin} ve {b:e}", named=True) == []
    assert named.problems("{a:in} ve {c}", named=True) == ["{a:in}", "{c}"]
    assert named.problems("{a} burada olmamalı", named=False) == ["{a}"]


def test_seed_validation_rejects_a_wrong_placeholder():
    known = set(K.all_keys())
    fields = ("title", "keynote", "summary")
    key = "syn_pair:moon:venus:soft"
    assert validate(key, {"status": "review", "keynote": "{a:nin} kalbi"}, known, fields) == []
    errors = validate(key, {"status": "review", "keynote": "{a:in} kalbi"}, known, fields)
    assert errors == [f"{key}: “keynote” içinde geçersiz yer tutucu {{a:in}}"]
    errors = validate("syn_area:moods:high", {"status": "review", "summary": "{a}"}, known, fields)
    assert errors == ["syn_area:moods:high: “summary” içinde geçersiz yer tutucu {a}"]


def test_every_pair_text_names_someone_and_fills_cleanly():
    data, _errors = load_data()
    for key in (k for k in K.all_keys() if K.has_names(k)):
        for name in ("keynote", "summary"):
            text = data[key][name]
            filled = named.fill(text, {"a": "Ayşe", "b": "Mehmet"})
            assert not set("{}") & set(filled), key
        assert named.PLACEHOLDER.search(data[key]["keynote"] + data[key]["summary"]), key


# --- messages ----------------------------------------------------------------------------


TEXTS = {
    K.syn_pair_key("moon", "venus", "soft"): Text("{b}, {a:nin} duygularına şefkatle karşılık verir", "…"),
    K.aspect_key("square"): Text("Kare: sürtünme", "Kare açı…"),
}


def test_message_names_the_owner_of_each_point():
    builder = MessageBuilder(("Ayşe", "Mehmet"), TEXTS)
    # Ayşe's Moon trine Mehmet's Venus: the text's {a} is the Moon's owner.
    message = builder.build(contact("moon", "venus", "trine"))
    assert [s["owned"] for s in message["sides"]] == ["Ayşe’nin Ay’ı", "Mehmet’in Venüs’ü"]
    assert message["keynote"] == "Mehmet, Ayşe’nin duygularına şefkatle karşılık verir"
    assert message["effect"] == "harmony"
    # Ayşe's Venus trine Mehmet's Moon: the same text, the names swap.
    message = builder.build(contact("venus", "moon", "trine"))
    assert [s["owned"] for s in message["sides"]] == ["Mehmet’in Ay’ı", "Ayşe’nin Venüs’ü"]
    assert [s["person"] for s in message["sides"]] == [2, 1]
    assert message["keynote"] == "Ayşe, Mehmet’in duygularına şefkatle karşılık verir"
    assert message["key"] == "venus-moon"


def test_message_without_a_pair_text_falls_back_to_the_aspect_type():
    builder = MessageBuilder(("Ayşe", "Mehmet"), TEXTS)
    message = builder.build(contact("sun", "asc", "square", harmony=0, tension=1))
    assert message["text"] is None
    assert message["keynote"] == "Kare: sürtünme"
    assert message["sides"][1]["owned"] == "Mehmet’in yükseleni"
    assert message["effect"] == "tension"


def test_effect_and_split():
    assert effect(contact("sun", "mars", "opposition", harmony=0.5, tension=0.5)) == "mixed"
    messages = [{"orb": orb} for orb in (0.5, 2.0, 4.0, 5.0, 6.0)]
    assert [len(part) for part in split(messages)] == [3, 2]  # never fewer than three up front
    messages = [{"orb": orb} for orb in (0.5, 1.0, 1.5, 2.0, 6.0)]
    assert [len(part) for part in split(messages)] == [4, 1]


def test_standouts():
    def area(key, score, band="mid"):
        return {"key": key, "score": score, "band": band}

    found = standouts([area("moods", 80, "high"), area("mind", 35, "low"), area("luck", 99, "quiet")])
    assert (found["best"]["key"], found["hardest"]["key"], found["even"]) == ("moods", "mind", False)
    found = standouts([area("moods", 55), area("mind", 50)])
    assert (found["best"], found["hardest"], found["even"]) == (None, None, True)
    # No area is hard when even the lowest one flows.
    found = standouts([area("moods", 90, "high"), area("mind", 70, "high")])
    assert (found["best"]["key"], found["hardest"]) == ("moods", None)


# --- page --------------------------------------------------------------------------------


@pytest.mark.django_db
def test_reading_page_scores_and_names_both_people(client, cities, legal):  # noqa: F811
    client.post(SYNASTRY, pair_post(cities["izmir"], COUPLE))
    chart = Chart.objects.get()
    html = client.get(chart.get_absolute_url()).content.decode()

    harmony = int(re.search(r'data-harmony="(\d+)"', html)[1])
    tension = int(re.search(r'data-tension="(\d+)"', html)[1])
    assert harmony + tension == 100
    assert html.count("data-area-row=") == 6
    assert html.count('data-area="') == 6
    for area in ("Ruh halleri ve duygular", "Aşk ve zevk", "Temel kimlikler", "Akıl ve iletişim"):
        assert area in html
    assert "Şans ve fırsatlar" in html
    assert "Sorumluluk duygusu" in html
    assert "Başlıklar bir bakışta" in html
    assert "Bağ yoğunluğu" in html

    # Messages name the people with the right endings and leave no placeholder behind.
    assert html.count("data-message=") >= 6
    assert "Ayşe’nin" in html
    assert "Mehmet’in" in html
    assert not re.search(r"\{[ab](:\w+)?\}", html)
    ids = re.findall(r'id="(m-[^"]+)"', html)
    assert len(ids) == len(set(ids))
    # The top contacts link to cards on the page.
    for target in re.findall(r'class="top-contact" href="#([^"]+)"', html):
        assert f'id="{target}"' in html
    assert f'href="{chart.get_absolute_url()}?teknik"' in html
    assert "uzman incelemesinden" in html  # texts are still in review
