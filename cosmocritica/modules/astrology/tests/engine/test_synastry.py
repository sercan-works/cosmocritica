import json
from datetime import UTC, datetime

import pytest

from cosmocritica.astro.provider import wrap180
from cosmocritica.modules.astrology.engine import compute_natal
from cosmocritica.modules.astrology.engine.data.aspects import SYNASTRY_ORB_SCALE
from cosmocritica.modules.astrology.engine.synastry import compute_synastry, overlay
from cosmocritica.modules.astrology.engine.transits import natal_points


@pytest.fixture(scope="module")
def pair(provider):
    a = compute_natal(provider, datetime(1990, 3, 21, 5, 15, tzinfo=UTC), 41.01384, 28.94966)
    b = compute_natal(provider, datetime(1988, 8, 2, 18, 40, tzinfo=UTC), 38.41272, 27.13838)
    return a, b


def test_synastry_aspects_cross_the_two_charts(pair):
    a, b = pair
    result = compute_synastry(a, b)
    json.dumps(result)
    lon_a = {p.key: p.lon for p in natal_points(a)}
    lon_b = {p.key: p.lon for p in natal_points(b)}
    assert result["aspects"]
    for x in result["aspects"]:
        assert "applying" not in x
        assert x["major"]
        assert x["orb"] <= 8 * 1.25 * SYNASTRY_ORB_SCALE
        sep = abs(float(wrap180(lon_b[x["b"]] - lon_a[x["a"]])))
        assert abs(sep - x["angle"]) == pytest.approx(x["orb"], abs=1e-9)
    assert sum(result["tones"].values()) == len(result["aspects"])
    assert result["input_hashes"] == [a["input_hash"], b["input_hash"]]


def test_synastry_is_symmetric_up_to_sides(pair):
    a, b = pair
    ab = {(x["a"], x["b"], x["aspect"]) for x in compute_synastry(a, b)["aspects"]}
    ba = {(x["b"], x["a"], x["aspect"]) for x in compute_synastry(b, a)["aspects"]}
    assert ab == ba


def test_house_overlays(pair):
    a, b = pair
    result = compute_synastry(a, b)
    a_in_b = result["overlays"]["a_in_b"]
    assert set(a_in_b) == set(a["bodies"]) | {"asc", "mc"}
    assert all(1 <= h <= 12 for h in a_in_b.values())
    # A chart's own Ascendant falls in its own first house; the overlay agrees.
    assert overlay(a, a)["asc"] == 1


def test_overlay_needs_the_hosts_birth_time(provider, pair):
    a, _b = pair
    no_time = compute_natal(provider, datetime(1988, 8, 2, 12, tzinfo=UTC), 38.4, 27.1, time_known=False)
    result = compute_synastry(a, no_time)
    assert result["overlays"]["a_in_b"] is None
    assert "asc" not in result["overlays"]["b_in_a"]
    assert not {x["b"] for x in result["aspects"]} & {"asc", "mc"}
