"""Transits against the real ephemeris: positions at a moment and the slow-planet timeline."""

import json
from datetime import UTC, datetime

import numpy as np
import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.provider import wrap180
from cosmocritica.modules.astrology.engine import compute_natal
from cosmocritica.modules.astrology.engine.data.aspects import TRANSIT_ASPECTS, TRANSIT_ORB_SCALE
from cosmocritica.modules.astrology.engine.transits import (
    SLOW_BODIES,
    _windows,
    compute_transits,
    natal_points,
    transit_timeline,
)

BIRTH = datetime(1990, 3, 21, 5, 15, tzinfo=UTC)
ISTANBUL = (41.01384, 28.94966)
NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)
ANGLE = {a.key: a.angle for a in TRANSIT_ASPECTS}


@pytest.fixture(scope="module")
def natal(provider):
    return compute_natal(provider, BIRTH, *ISTANBUL)


@pytest.fixture(scope="module")
def natal_no_time(provider):
    return compute_natal(provider, BIRTH, *ISTANBUL, time_known=False)


@pytest.fixture(scope="module")
def transits(provider, natal):
    return compute_transits(provider, natal, NOW)


@pytest.fixture(scope="module")
def timeline(provider, natal):
    return transit_timeline(provider, natal, NOW, days=730)


def separation(provider, body: str, moment: str, target_lon: float) -> float:
    t = datetime.fromisoformat(moment)
    lon = float(provider.longitudes(provider.to_tt(t), [Body(body)])[Body(body)])
    return abs(float(wrap180(lon - target_lon)))


# --- one moment ------------------------------------------------------------------------


def test_transits_are_json_and_dated(transits):
    json.dumps(transits)
    assert transits["at_utc"] == NOW.isoformat()
    assert len(transits["bodies"]) == 14


def test_transit_bodies_get_natal_houses(transits, natal):
    cusps = [c["lon"] for c in natal["houses"]["cusps"]]
    for body in transits["bodies"].values():
        assert 1 <= body["house"] <= 12
    sun = transits["bodies"]["sun"]["lon"]
    house = transits["bodies"]["sun"]["house"]
    start, end = cusps[house - 1], cusps[house % 12]
    assert (sun - start) % 360 < (end - start) % 360


def test_transit_aspects_use_quarter_orbs(transits, natal):
    natal_lon = {p.key: p.lon for p in natal_points(natal)}
    assert transits["aspects"]
    for a in transits["aspects"]:
        assert a["major"]
        assert a["a"] in transits["bodies"]
        assert a["b"] in natal_lon
        # Widest possible transit orb: conjunction × luminary = 8 × 1.25 × 0.25.
        assert a["orb"] <= 8 * 1.25 * TRANSIT_ORB_SCALE
        sep = abs(float(wrap180(transits["bodies"][a["a"]]["lon"] - natal_lon[a["b"]])))
        assert abs(sep - a["angle"]) == pytest.approx(a["orb"], abs=1e-9)


def test_without_birth_time_no_houses_or_angle_targets(provider, natal_no_time):
    result = compute_transits(provider, natal_no_time, NOW)
    assert all(b["house"] is None for b in result["bodies"].values())
    assert not {a["b"] for a in result["aspects"]} & {"asc", "mc"}


# --- timeline --------------------------------------------------------------------------


def test_timeline_only_slow_bodies_and_watched_targets(timeline):
    assert timeline
    assert {e["body"] for e in timeline} <= {str(b) for b in SLOW_BODIES}
    targets = {e["target"] for e in timeline}
    assert not targets & {"north_node", "south_node", "chiron", "lilith"}
    assert targets & {"asc", "mc"}


def test_exact_passes_are_exact(provider, timeline, natal):
    natal_lon = {p.key: p.lon for p in natal_points(natal)}
    passes = [(e, x) for e in timeline for x in e["exact"]]
    assert len(passes) > 20
    for event, moment in passes:
        sep = separation(provider, event["body"], moment, natal_lon[event["target"]])
        assert sep == pytest.approx(ANGLE[event["aspect"]], abs=0.002), event


def test_window_edges_sit_on_the_orb(provider, timeline, natal):
    natal_lon = {p.key: p.lon for p in natal_points(natal)}
    for event in timeline:
        for moment, clipped in (
            (event["start"], event["starts_before"]),
            (event["end"], event["ends_after"]),
        ):
            if clipped:
                continue
            sep = separation(provider, event["body"], moment, natal_lon[event["target"]])
            assert abs(sep - ANGLE[event["aspect"]]) == pytest.approx(event["orb"], abs=0.002), event


def test_retrograde_loops_give_several_exact_passes(timeline):
    assert any(len(e["exact"]) >= 2 for e in timeline)
    for e in timeline:
        assert e["start"] <= min(e["exact"] or [e["start"]])
        assert max(e["exact"] or [e["end"]]) <= e["end"]
        if e["exact"]:
            assert e["min_orb"] == 0.0
            assert e["miss"] is None
        else:
            assert 0.0 < e["min_orb"] <= e["orb"]
            assert e["miss"] in ("past", "future", "station")
            if e["miss"] == "past":
                assert e["starts_before"]
            if e["miss"] == "future":
                assert e["ends_after"]


def test_timeline_is_sorted_by_first_exact_or_start(timeline):
    keys = [(e["exact"] or [e["start"]])[0] for e in timeline]
    assert keys == sorted(keys)


def test_windows_interpolate_edges_and_passes():
    distance = np.array([0.5, 0.2, -0.1, -0.6, -2.0, -1.5, -0.4])
    first, second = _windows(distance, 1.0)
    assert first["starts_before"] is True
    assert first["start"] == 0.0
    assert first["exact"] == [pytest.approx(1 + 0.2 / 0.3)]
    assert first["end"] == pytest.approx(3 + 0.4 / 1.4)
    assert first["min_orb"] == 0.0
    assert second["ends_after"] is True
    assert second["start"] == pytest.approx(5 + 0.5 / 1.1)
    assert second["exact"] == []
    assert second["min_orb"] == pytest.approx(0.4)
    assert second["miss"] == "future"  # still closing in when the period ends


def test_windows_tell_why_there_is_no_exact_pass():
    past = _windows(np.array([0.3, 0.6, 0.9, 1.5]), 1.0)[0]
    assert past["miss"] == "past"
    station = _windows(np.array([1.5, 0.8, 0.5, 0.7, 1.2]), 1.0)[0]
    assert station["miss"] == "station"
    assert station["min_orb"] == pytest.approx(0.5)


def test_windows_ignore_the_wrap_at_180_degrees():
    run = _windows(np.array([179.5, -0.5, 0.4]), 1.0)[0]
    assert run["exact"] == [pytest.approx(1 + 0.5 / 0.9)]
