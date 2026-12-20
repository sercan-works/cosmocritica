from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from cosmocritica.astro.bodies import WESTERN_BODIES, Body
from cosmocritica.modules.astrology.engine.rectification import (
    EVENT_BOOST,
    Grid,
    LifeEvent,
    Timing,
    build_grid,
    event_evidence,
    event_timing,
    infer,
)
from cosmocritica.modules.astrology.engine.rectification.events import (
    MAX_SPREAD,
    REPORTED_HITS,
    YEAR_DAYS,
    _progressed,
)
from cosmocritica.modules.astrology.engine.rectification.family import Point

ISTANBUL = (41.0082, 28.9784)
BIRTH = datetime(1995, 6, 15, 10, tzinfo=UTC)
DAY = (datetime(2014, 3, 12, tzinfo=UTC), datetime(2014, 3, 13, tzinfo=UTC))
MONTH = (datetime(2014, 3, 1, tzinfo=UTC), datetime(2014, 4, 1, tzinfo=UTC))
YEAR = (datetime(2014, 1, 1, tzinfo=UTC), datetime(2015, 1, 1, tzinfo=UTC))


def planet_grid(make_grid, **lons) -> Grid:
    """Synthetic grid (Ascendant 0°→359°) with every body parked far from the action at 200°."""
    base = make_grid()
    positions = {body: np.full(base.n, float(lons.get(body.value, 200.0))) for body in WESTERN_BODIES}
    return Grid(times_utc=base.times_utc, asc=base.asc, mc=base.mc, lons=positions)


def timing(transits=(), arc=30.0, arc_spread=0.0, moon_shift=0.0, moon_spread=0.0) -> Timing:
    return Timing(tuple(transits), arc, arc_spread, moon_shift, moon_spread)


def ratio_at(ev, grid, asc):
    return float(np.exp(ev.loglik[int(np.argmin(np.abs(grid.asc - asc)))]))


# --- timing ---------------------------------------------------------------------------


def test_progressions_take_a_day_for_each_year():
    later = BIRTH + timedelta(days=YEAR_DAYS * 30)
    assert _progressed(BIRTH, later) - BIRTH == pytest.approx(timedelta(days=30), abs=timedelta(seconds=1))


def test_timing_of_a_dated_event(provider):
    t = event_timing(provider, BIRTH, *DAY)
    # 18.7 years after a June birth: the Sun's arc is a little under a degree a year.
    assert t.arc == pytest.approx(17.88, abs=0.05)
    assert t.arc_spread < 0.01
    assert t.moon_shift_spread < 0.1
    names = {p.name for p in t.transits}
    assert names == {"jupiter", "saturn", "uranus", "neptune", "pluto"}
    # Saturn in Scorpio in March 2014.
    saturn = next(p for p in t.transits if p.name == "saturn")
    assert 210.0 < saturn.lon < 240.0


def test_vaguer_dates_spread_wider(provider):
    day, month, year = (event_timing(provider, BIRTH, *w) for w in (DAY, MONTH, YEAR))
    assert day.arc_spread < month.arc_spread < year.arc_spread < 0.6
    assert day.moon_shift_spread < month.moon_shift_spread < year.moon_shift_spread
    assert 5.0 < year.moon_shift_spread < 8.0
    # Jupiter moves too far in a year to say anything; the slow ones stay.
    assert "jupiter" in {p.name for p in month.transits}
    assert "jupiter" not in {p.name for p in year.transits}
    assert all(p.spread <= MAX_SPREAD for p in year.transits)


def test_timing_validates(provider):
    with pytest.raises(ValueError, match="after the birth"):
        event_timing(provider, BIRTH, BIRTH - timedelta(days=2), BIRTH - timedelta(days=1))
    with pytest.raises(ValueError, match="aware"):
        event_timing(provider, BIRTH.replace(tzinfo=None), *DAY)
    with pytest.raises(ValueError, match="end before"):
        event_timing(provider, BIRTH, DAY[1], DAY[0])


# --- evidence -------------------------------------------------------------------------


def test_a_transit_on_the_ascendant(make_grid):
    grid = planet_grid(make_grid)
    saturn = Point("saturn", 100.0)
    marriage = event_evidence(LifeEvent("e1", "marriage", timing([saturn])), grid)
    move = event_evidence(LifeEvent("e1", "move", timing([saturn])), grid)
    assert marriage.key == "event:e1"
    assert marriage.kind == "event"
    # A marriage is about the horizon: a full hit there doubles the odds; a move counts it half.
    assert ratio_at(marriage, grid, 100.0) == pytest.approx(1 + EVENT_BOOST)
    assert ratio_at(move, grid, 100.0) == pytest.approx(1 + EVENT_BOOST * 0.5)
    # …and the other way round on the meridian (MC = ASC + 270° on 100° → ASC 190°).
    assert ratio_at(move, grid, 190.0) == pytest.approx(1 + EVENT_BOOST)
    assert ratio_at(marriage, grid, 190.0) == pytest.approx(1 + EVENT_BOOST * 0.5)
    # Nothing on the angles, nothing gained (the parked planets' own hits are elsewhere).
    assert ratio_at(marriage, grid, 150.0) == pytest.approx(1.0)


def test_solar_arc_brings_the_angles_to_a_planet(make_grid):
    grid = planet_grid(make_grid, saturn=230.0)
    ev = event_evidence(LifeEvent("e1", "marriage", timing(arc=30.0)), grid)
    # Directed Ascendant (ASC + 30°) on natal Saturn (230°), or on its opposite (50°).
    assert ratio_at(ev, grid, 200.0) > 1.75
    assert ratio_at(ev, grid, 20.0) > 1.75


def test_solar_arc_brings_a_planet_to_the_angles(make_grid):
    grid = planet_grid(make_grid, saturn=230.0)
    ev = event_evidence(LifeEvent("e1", "marriage", timing(arc=30.0)), grid)
    # Directed Saturn (260°) on the Ascendant or Descendant.
    assert ratio_at(ev, grid, 260.0) > 1.75
    assert ratio_at(ev, grid, 80.0) > 1.75


def test_the_progressed_moon(make_grid):
    grid = planet_grid(make_grid, moon=10.0)
    ev = event_evidence(LifeEvent("e1", "sudden", timing(arc=0.5, moon_shift=50.0)), grid)
    # Progressed Moon at 60° on the Ascendant: 0.6 for the technique.
    assert ratio_at(ev, grid, 60.0) == pytest.approx(1 + EVENT_BOOST * 0.6)


def test_a_vague_date_weakens_the_hit(make_grid):
    grid = planet_grid(make_grid)
    sharp = event_evidence(LifeEvent("e", "marriage", timing([Point("saturn", 100.0)])), grid)
    vague = event_evidence(LifeEvent("e", "marriage", timing([Point("saturn", 100.0, 3.0)])), grid)
    assert ratio_at(vague, grid, 100.0) == pytest.approx(1 + EVENT_BOOST * 2.0 / 5.0)
    assert ratio_at(vague, grid, 100.0) < ratio_at(sharp, grid, 100.0)


def test_one_event_is_worth_at_most_two_to_one(make_grid):
    grid = planet_grid(make_grid, sun=100.0, moon=100.0, venus=100.0, mars=100.0, saturn=100.0)
    transits = [Point(name, 100.0) for name in ("jupiter", "saturn", "uranus", "neptune", "pluto")]
    ev = event_evidence(LifeEvent("e", "loss", timing(transits, arc=0.2, moon_shift=0.1)), grid)
    assert np.exp(ev.loglik).max() <= 1 + EVENT_BOOST + 1e-9
    assert len(ev.meta["hits"]) == REPORTED_HITS
    peaks = [h["peak"] for h in ev.meta["hits"]]
    assert peaks == sorted(peaks, reverse=True)


def test_hits_name_their_signs(make_grid):
    grid = planet_grid(make_grid)
    ev = event_evidence(LifeEvent("e", "marriage", timing([Point("pluto", 100.0)])), grid)
    asc_hit = next(h for h in ev.meta["hits"] if (h["technique"], h["target"]) == ("transit", "asc"))
    assert asc_hit["signs"] == ["cancer"]  # 100° = 10° Cancer
    assert ev.meta["event"] == "marriage"


def test_events_need_planets_and_a_kind(make_grid):
    with pytest.raises(ValueError, match="planet positions"):
        event_evidence(LifeEvent("e", "move", timing()), make_grid())
    with pytest.raises(ValueError, match="not a valid"):
        LifeEvent("e", "lottery", timing())
    with pytest.raises(ValueError, match="key"):
        LifeEvent("", "move", timing())


def test_on_a_real_day(provider):
    grid = build_grid(
        provider,
        datetime(1995, 6, 14, 21, tzinfo=UTC),
        datetime(1995, 6, 15, 21, tzinfo=UTC),
        *ISTANBUL,
        house_system="placidus",
    )
    for kind, window in (("move", DAY), ("marriage", YEAR), ("sibling_birth", MONTH)):
        ev = event_evidence(LifeEvent("e", kind, event_timing(provider, BIRTH, *window)), grid)
        ratio = np.exp(ev.loglik)
        assert ratio.max() <= 1 + EVENT_BOOST + 1e-9
        # It favours part of the day, not all of it.
        assert 0.05 < (ratio > 1.2).mean() < 0.6
        shares = infer(grid, [ev]).sign_shares()
        assert max(shares.values()) < 0.2
    assert Body.SUN.value == "sun"
