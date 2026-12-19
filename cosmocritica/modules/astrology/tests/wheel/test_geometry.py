import itertools
import math
import re

import pytest

from cosmocritica.modules.astrology.wheel import geometry as G


def circular_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def test_reference_point_is_on_the_left():
    x, y = G.point(100, 123.0, 123.0)
    assert (x, y) == pytest.approx((G.CENTER - 100, G.CENTER))


def test_longitude_runs_counterclockwise():
    # 90° after the Ascendant is the IC side (bottom of the screen, larger y).
    x, y = G.point(100, 90.0, 0.0)
    assert (x, y) == pytest.approx((G.CENTER, G.CENTER + 100))
    x, y = G.point(100, 270.0, 0.0)
    assert (x, y) == pytest.approx((G.CENTER, G.CENTER - 100))


def test_fmt_has_no_negative_zero():
    assert G.fmt(-0.00001) == "0"
    assert G.fmt(12.345678) == "12.35"


def test_sector_path_starts_and_ends_on_the_rings():
    d = G.sector_path(0, 30, 200, 100, 0)
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
    start = numbers[:2]
    assert start == pytest.approx(G.point(200, 0, 0), abs=0.01)
    assert d.endswith("Z")


@pytest.mark.parametrize(
    "longitudes",
    [
        {"a": 10.0, "b": 11.0, "c": 12.0},
        {"a": 359.0, "b": 1.0},
        {"a": 100.0, "b": 100.0, "c": 100.5, "d": 250.0},
        {f"p{i}": 50.0 + i for i in range(8)},
    ],
)
def test_spread_keeps_glyphs_apart_and_in_order(longitudes):
    shown = G.spread(longitudes)
    keys = sorted(longitudes, key=lambda k: (longitudes[k], k))
    for a, b in itertools.pairwise(keys):
        assert circular_gap(shown[a], shown[b]) >= G.GLYPH_GAP - 1e-6
    for key, lon in longitudes.items():
        assert circular_gap(shown[key], lon) <= len(longitudes) * G.GLYPH_GAP


def test_spread_leaves_separated_bodies_alone():
    longitudes = {"a": 10.0, "b": 100.0, "c": 200.0}
    assert G.spread(longitudes) == pytest.approx(longitudes)


def test_spread_result_is_normalised():
    shown = G.spread({"a": 0.0, "b": 0.5, "c": 1.0})
    assert all(0.0 <= v < 360.0 for v in shown.values())
    assert not any(math.isnan(v) for v in shown.values())
