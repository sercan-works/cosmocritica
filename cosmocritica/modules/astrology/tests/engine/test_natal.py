"""End-to-end natal charts against the real ephemeris.

Positions and houses themselves are validated against Swiss Ephemeris and JPL Horizons
in cosmocritica/astro/tests; these tests check how the engine assembles them.
"""

import json
from datetime import UTC, datetime

import pytest

from cosmocritica.astro.bodies import WESTERN_BODIES
from cosmocritica.astro.houses import HouseSystem
from cosmocritica.astro.provider import NodeMode
from cosmocritica.modules.astrology.engine import ENGINE_VERSION, compute_natal, input_hash

BIRTH = datetime(2024, 1, 1, 12, tzinfo=UTC)
ISTANBUL = (41.0082, 28.9784)


@pytest.fixture(scope="module")
def chart(provider):
    return compute_natal(provider, BIRTH, *ISTANBUL)


def test_metadata(chart, provider):
    assert chart["engine_version"] == ENGINE_VERSION
    assert chart["provider"] == provider.id
    assert chart["node_mode"] == "true"
    assert chart["time_known"] is True
    assert chart["location"] == {"lat": 41.0082, "lon": 28.9784}
    assert chart["input_hash"] == input_hash(BIRTH, provider.id, latitude=41.0082, longitude=28.9784)
    json.dumps(chart)  # stored as JSON


def test_bodies(chart):
    bodies = chart["bodies"]
    assert list(bodies) == [str(b) for b in WESTERN_BODIES]
    assert (bodies["sun"]["sign"], bodies["sun"]["house"]) == ("capricorn", 8)
    assert (bodies["moon"]["sign"], bodies["moon"]["house"]) == ("virgo", 5)
    mercury = bodies["mercury"]
    assert (mercury["sign"], mercury["house"], mercury["retrograde"]) == ("sagittarius", 7, True)
    assert mercury["dignities"] == ["detriment"]
    assert bodies["chiron"]["sign"] == "aries"
    assert bodies["lilith"]["sign"] == "virgo"
    assert bodies["south_node"]["lon"] == pytest.approx((bodies["north_node"]["lon"] + 180) % 360)


def test_angles_and_houses(chart):
    angles = chart["angles"]
    assert angles["asc"]["sign"] == "gemini"
    assert angles["mc"]["sign"] == "aquarius"
    assert angles["dsc"]["sign"] == "sagittarius"
    assert angles["ic"]["sign"] == "leo"
    houses = chart["houses"]
    assert houses["requested"] == houses["system"] == "placidus"
    assert len(houses["cusps"]) == 12
    assert houses["cusps"][0]["lon"] == pytest.approx(angles["asc"]["lon"])
    assert houses["cusps"][9]["lon"] == pytest.approx(angles["mc"]["lon"])


def test_aspects(chart):
    by_pair = {(a["a"], a["b"]): a for a in chart["aspects"]}
    sun_moon = by_pair[("sun", "moon")]
    assert sun_moon["aspect"] == "trine"
    assert sun_moon["applying"] is False  # waning Moon moving away from the trine
    assert by_pair[("pluto", "asc")]["out_of_sign"] is True
    assert not any("south_node" in (a["a"], a["b"]) for a in chart["aspects"])
    assert ("asc", "mc") not in by_pair


def test_chart_features(chart):
    assert chart["chart_ruler"] == {"modern": "mercury", "traditional": "mercury"}
    assert {"by": "sign", "key": "sagittarius", "bodies": ["mercury", "venus", "mars"]} in chart["stelliums"]
    assert sum(len(v) for v in chart["balance"]["elements"].values()) == 10
    assert chart["balance"]["hemispheres"] is not None


def test_unknown_birth_time_leaves_out_houses_and_angles(provider):
    chart = compute_natal(provider, BIRTH, *ISTANBUL, time_known=False)
    assert chart["angles"] is None
    assert chart["houses"] is None
    assert chart["chart_ruler"] is None
    assert chart["balance"]["hemispheres"] is None
    assert all(b["house"] is None for b in chart["bodies"].values())
    assert not any({"asc", "mc"} & {a["a"], a["b"]} for a in chart["aspects"])
    assert chart["input_hash"] != compute_natal(provider, BIRTH, *ISTANBUL)["input_hash"]


def test_polar_birthplace_falls_back_to_porphyry(provider):
    chart = compute_natal(provider, BIRTH, 69.6492, 18.9553)  # Tromsø
    assert chart["houses"]["requested"] == "placidus"
    assert chart["houses"]["system"] == "porphyry"


def test_input_hash_covers_every_input(provider):
    base = {"latitude": 41.0082, "longitude": 28.9784}
    reference = input_hash(BIRTH, provider.id, **base)
    variants = [
        input_hash(BIRTH.replace(minute=1), provider.id, **base),
        input_hash(BIRTH, provider.id, latitude=41.0083, longitude=28.9784),
        input_hash(BIRTH, provider.id, latitude=41.0082, longitude=28.9785),
        input_hash(BIRTH, provider.id, **base, house_system=HouseSystem.WHOLE_SIGN),
        input_hash(BIRTH, provider.id, **base, node_mode=NodeMode.MEAN),
        input_hash(BIRTH, provider.id, **base, time_known=False),
        input_hash(BIRTH, "other-provider", **base),
    ]
    assert len({reference, *variants}) == len(variants) + 1
