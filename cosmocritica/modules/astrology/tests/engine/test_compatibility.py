"""Relationship scores from synastry aspects (pure)."""

import pytest

from cosmocritica.modules.astrology.engine import compatibility as C


def aspect(a, b, kind, orb=0.0, major=True):
    return {"a": a, "b": b, "aspect": kind, "orb": orb, "major": major}


def test_only_major_aspects_between_read_points_are_scored():
    assert C.readable(aspect("moon", "venus", "trine"))
    assert C.readable(aspect("asc", "pluto", "square"))
    assert C.readable(aspect("jupiter", "saturn", "trine"))
    assert not C.readable(aspect("moon", "venus", "quincunx", major=False))
    assert not C.readable(aspect("chiron", "venus", "trine"))
    assert not C.readable(aspect("mc", "sun", "conjunction"))
    # The age gap alone explains these: everyone born that year shares them.
    assert not C.readable(aspect("saturn", "saturn", "conjunction"))
    assert not C.readable(aspect("pluto", "neptune", "sextile"))


def test_tightness_falls_from_exact_to_the_edge_of_the_orb():
    assert C.tightness(aspect("sun", "moon", "conjunction", 0.0)) == 1.0
    # Synastry orb for a Sun–Moon conjunction: 8 × 0.75 × 1.25 (luminary) = 7.5°.
    assert C.tightness(aspect("sun", "moon", "conjunction", 7.5)) == pytest.approx(C.EDGE_TIGHTNESS)
    assert C.tightness(aspect("venus", "mars", "square", 2.625)) == pytest.approx(0.625)


@pytest.mark.parametrize(
    ("a", "b", "kind", "share"),
    [
        ("moon", "venus", "trine", 1.0),
        ("sun", "mars", "square", 0.0),
        ("sun", "mars", "opposition", 0.25),
        ("venus", "saturn", "square", 0.2),  # Venus softens the square
        ("venus", "jupiter", "opposition", 0.5),  # the stronger benefic wins, not both
        ("sun", "moon", "conjunction", 0.85),
        ("moon", "saturn", "conjunction", 0.4),  # the harder planet decides
        ("venus", "jupiter", "conjunction", 1.0),
    ],
)
def test_ease(a, b, kind, share):
    assert C.ease(aspect(a, b, kind)) == pytest.approx(share)


def test_a_contact_counts_in_the_areas_of_both_points():
    assert C.areas_of("moon", "venus") == ["moods", "love"]
    assert C.areas_of("venus", "mars") == ["love"]
    assert C.areas_of("asc", "pluto") == ["identity"]
    assert C.areas_of("saturn", "jupiter") == ["luck", "duty"]


def test_score_splits_harmony_from_tension_by_area():
    result = C.score(
        [
            aspect("moon", "venus", "trine", 0.5),
            aspect("mercury", "saturn", "square", 1.0),
            aspect("chiron", "sun", "conjunction", 0.1),  # not scored
        ]
    )
    assert [c["aspect"]["a"] for c in result["contacts"]] == ["moon", "mercury"]  # heaviest first
    areas = {a["key"]: a for a in result["areas"]}
    assert areas["moods"]["contacts"] == areas["love"]["contacts"] == [0]
    assert areas["moods"]["score"] > 62
    assert areas["moods"]["band"] == "high"
    assert areas["mind"]["score"] < 46
    assert areas["mind"]["band"] == "low"
    assert areas["duty"]["contacts"] == [1]
    assert areas["identity"] == {
        "key": "identity",
        "score": 50,
        "band": "quiet",
        "harmony": 0,
        "tension": 0,
        "contacts": [],
    }
    assert result["harmony_pct"] + result["tension_pct"] == 100
    assert result["intensity"] == "light"


def test_thin_evidence_stays_near_the_middle():
    one_loose_trine = C.score([aspect("mercury", "jupiter", "sextile", 4.5)])
    assert 50 < one_loose_trine["harmony_pct"] < 62
    assert C.score([])["harmony_pct"] == 50


def test_many_tight_hard_contacts_read_as_tension():
    hard = [
        aspect("sun", "moon", "square", 0.5),
        aspect("venus", "mars", "square", 0.5),
        aspect("moon", "saturn", "opposition", 0.5),
        aspect("mercury", "mercury", "square", 0.5),
        aspect("mars", "pluto", "conjunction", 0.5),
    ]
    result = C.score(hard)
    assert result["harmony_band"] == "low"
    assert result["tension_pct"] > 70


def test_bands():
    assert [C.intensity(w) for w in (5, 10, 12, 20)] == ["light", "moderate", "strong", "intense"]
    assert [C.harmony_band(p) for p in (70, 55, 40)] == ["high", "mid", "low"]
    assert C.area_band(90, 0.1) == "quiet"
