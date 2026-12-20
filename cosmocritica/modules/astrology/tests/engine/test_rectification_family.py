from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.modules.astrology.engine.rectification import (
    ECHO_BOOST,
    KIN_WEIGHT,
    Grid,
    Kin,
    Point,
    Relative,
    build_grid,
    echo_evidence,
    infer,
    relative_points,
)
from cosmocritica.modules.astrology.engine.rectification.family import (
    MAX_SPREAD,
    ORB_DEGREES,
    arc_span,
    closeness,
    target_longitudes,
)

from .conftest import GRID_START

ISTANBUL = (41.0082, 28.9784)


def parent(lon, spread=0.0, kin=Kin.MOTHER, name="sun"):
    return Relative("r1", kin, (Point(name, lon, spread),))


# --- points ---------------------------------------------------------------------------


def test_point_and_relative_round_trip():
    rel = Relative("r1", "father", (Point("sun", 361.5, 0.25), Point("asc", -10.0, 2.0)))
    assert rel.kin is Kin.FATHER
    assert rel.points[0].lon == pytest.approx(1.5)
    assert rel.points[1].lon == pytest.approx(350.0)
    assert Relative.from_dict(rel.to_dict()) == rel


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"name": "pluto2", "lon": 1.0}, "Unknown point"),
        ({"name": "sun", "lon": float("nan")}, "finite"),
        ({"name": "sun", "lon": 1.0, "spread": -1.0}, "spread"),
    ],
)
def test_invalid_points(kwargs, match):
    with pytest.raises(ValueError, match=match):
        Point(**kwargs)


def test_relative_needs_a_key_and_distinct_points():
    with pytest.raises(ValueError, match="key"):
        Relative("", Kin.MOTHER, ())
    with pytest.raises(ValueError, match="distinct"):
        Relative("r", Kin.MOTHER, (Point("sun", 1.0), Point("sun", 2.0)))
    with pytest.raises(ValueError, match="not a valid"):
        Relative("r", "uncle", ())


def test_arc_crosses_zero_aries():
    mid, half = arc_span([355.0, 359.0, 3.0, 7.0])
    assert mid == pytest.approx(1.0)
    assert half == pytest.approx(6.0)
    assert arc_span([42.0]) == (42.0, 0.0)


def test_points_from_a_date_alone(provider):
    start = datetime(1965, 3, 11, 22, tzinfo=UTC)  # 12 March 1965, local day in Türkiye (UTC+2)
    points = {p.name: p for p in relative_points(provider, start, start + timedelta(days=1), Kin.MOTHER)}
    assert set(points) == {"sun", "moon", "saturn"}
    # In a day the Sun moves about a degree, the Moon twelve to fifteen, Saturn hardly at all.
    assert 0.45 < points["sun"].spread < 0.55
    assert 5.5 < points["moon"].spread < 8.0
    assert points["saturn"].spread < 0.1
    # Sun in Pisces on 12 March.
    assert 330.0 < points["sun"].lon < 360.0


def test_points_from_an_exact_time_and_place(provider):
    when = datetime(1965, 3, 12, 7, 30, tzinfo=UTC)
    points = {
        p.name: p
        for p in relative_points(
            provider, when, when, Kin.FATHER, latitude=ISTANBUL[0], longitude=ISTANBUL[1]
        )
    }
    assert set(points) == {"sun", "moon", "saturn", "asc", "mc"}
    assert all(p.spread == 0.0 for p in points.values())
    # The same as the natal chart's angles at that instant.
    grid = build_grid(provider, when, when + timedelta(minutes=4), *ISTANBUL, house_system="placidus")
    assert points["asc"].lon == pytest.approx(grid.asc[0], abs=1e-6)
    assert points["mc"].lon == pytest.approx(grid.mc[0], abs=1e-6)


def test_vague_time_drops_the_relatives_angles(provider):
    start = datetime(1965, 3, 12, 6, tzinfo=UTC)
    names = {
        p.name
        for p in relative_points(
            provider,
            start,
            start + timedelta(hours=4),
            Kin.MOTHER,
            latitude=ISTANBUL[0],
            longitude=ISTANBUL[1],
        )
    }
    assert names == {"sun", "moon", "saturn"}
    names = {
        p.name
        for p in relative_points(
            provider,
            start,
            start + timedelta(minutes=20),
            Kin.MOTHER,
            latitude=ISTANBUL[0],
            longitude=ISTANBUL[1],
        )
    }
    assert {"asc", "mc"} <= names


def test_kinship_decides_the_planets(provider):
    when = datetime(1990, 1, 1, tzinfo=UTC)
    assert {p.name for p in relative_points(provider, when, when, Kin.SPOUSE)} == {"sun", "moon", "venus"}
    assert {p.name for p in relative_points(provider, when, when, "sibling")} == {"sun", "moon"}


def test_points_validate_the_window(provider):
    when = datetime(1990, 1, 1, tzinfo=UTC)
    with pytest.raises(ValueError, match="aware"):
        relative_points(provider, when.replace(tzinfo=None), when, Kin.MOTHER)
    with pytest.raises(ValueError, match="end before"):
        relative_points(provider, when, when - timedelta(hours=1), Kin.MOTHER)


# --- the echo -------------------------------------------------------------------------


def test_closeness_peaks_on_the_point_and_vagueness_lowers_it():
    assert closeness(np.array([0.0]), 0.0)[0] == 1.0
    assert closeness(np.array([ORB_DEGREES]), 0.0)[0] == 0.0
    assert closeness(np.array([0.0]), 6.0)[0] == pytest.approx(ORB_DEGREES / (ORB_DEGREES + 6.0))
    # Wider but never stronger.
    assert closeness(np.array([5.0]), 6.0)[0] > 0.0


def test_a_parents_sun_on_the_ascendant_or_descendant(make_grid):
    grid = make_grid()  # Ascendant 0°→359° one degree a slice; MC = ASC + 270°
    ev = echo_evidence(parent(100.0), grid)
    assert ev.key == "family:r1"
    assert ev.kind == "family"
    ratio = np.exp(ev.loglik)
    assert ratio.max() == pytest.approx(1 + ECHO_BOOST)
    # Peaks where the Ascendant (100°) or Descendant (280°) is on the Sun, and where the MC
    # (190°) or IC (10°) is: four windows.
    peaks = {round(a) for a in grid.asc[ratio > 1.49]}
    assert peaks == {10, 100, 190, 280}
    assert ratio[np.abs(grid.asc - 50.0) < 1].max() == pytest.approx(1.0)


def test_kinship_weights(make_grid):
    grid = make_grid()
    for kin in (Kin.SPOUSE, Kin.SIBLING, Kin.CHILD):
        g = grid if kin is Kin.SPOUSE else with_cusps(grid)
        ev = echo_evidence(parent(100.0, kin=kin), g)
        assert np.exp(ev.loglik).max() == pytest.approx(1 + ECHO_BOOST * KIN_WEIGHT[kin])


def test_a_spouse_counts_only_on_the_first_seventh_axis(make_grid):
    grid = make_grid()
    ratio = np.exp(echo_evidence(parent(100.0, kin=Kin.SPOUSE), grid).loglik)
    assert {round(a) for a in grid.asc[ratio > ratio.max() - 1e-9]} == {100, 280}


def with_cusps(grid: Grid) -> Grid:
    """Equal houses from the Ascendant (enough to test the cusp targets)."""
    cusps = (grid.asc[:, None] + 30.0 * np.arange(12)[None, :]) % 360.0
    return Grid(times_utc=grid.times_utc, asc=grid.asc, mc=grid.mc, cusps=cusps)


def test_children_and_siblings_count_on_their_houses(make_grid):
    grid = with_cusps(make_grid())
    child = np.exp(echo_evidence(parent(100.0, kin=Kin.CHILD), grid).loglik)
    # 5th cusp = ASC + 120° on 100° → ASC 340°; 11th cusp = ASC + 300° → ASC 160°.
    assert {round(a) for a in grid.asc[child > child.max() - 1e-9]} == {160, 340}
    sibling = np.exp(echo_evidence(parent(100.0, kin=Kin.SIBLING), grid).loglik)
    # 3rd cusp = ASC + 60° → ASC 40°; 9th = ASC + 240° → ASC 220°.
    assert {round(a) for a in grid.asc[sibling > sibling.max() - 1e-9]} == {40, 220}


def test_cusp_targets_need_cusps(make_grid):
    with pytest.raises(ValueError, match="cusps"):
        echo_evidence(parent(100.0, kin=Kin.CHILD), make_grid())
    with pytest.raises(ValueError, match="twelve"):
        Grid(
            times_utc=(GRID_START, GRID_START + timedelta(minutes=4)),
            asc=np.zeros(2),
            mc=np.zeros(2),
            cusps=np.zeros((2, 11)),
        )


def test_two_hits_at_once_count_more_than_one(make_grid):
    grid = make_grid()
    one = echo_evidence(Relative("r", Kin.MOTHER, (Point("sun", 100.0),)), grid)
    two = echo_evidence(Relative("r", Kin.MOTHER, (Point("sun", 100.0), Point("moon", 100.5))), grid)
    # One degree off, where neither hit is full on its own.
    at = int(np.argmin(np.abs(grid.asc - 101.0)))
    assert two.loglik[at] > one.loglik[at]
    assert np.exp(two.loglik).max() <= 1 + ECHO_BOOST + 1e-9


def test_hits_name_the_signs_they_support(make_grid):
    ev = echo_evidence(parent(100.0), make_grid())  # 100° = 10° Cancer
    hits = {(h["point"], h["target"]): h for h in ev.meta["hits"]}
    assert set(hits) == {("sun", "asc"), ("sun", "dsc"), ("sun", "mc"), ("sun", "ic")}
    assert hits[("sun", "asc")]["signs"] == ["cancer"]
    assert hits[("sun", "dsc")]["signs"] == ["capricorn"]
    assert ev.meta["kin"] == "mother"


def test_a_vague_moon_is_weak_and_wide(make_grid):
    grid = make_grid()
    exact = np.exp(echo_evidence(parent(100.0, 0.0, name="moon"), grid).loglik)
    vague = np.exp(echo_evidence(parent(100.0, 7.0, name="moon"), grid).loglik)
    assert vague.max() < exact.max()
    assert (vague > 1.0 + 1e-9).sum() > (exact > 1.0 + 1e-9).sum()


def test_echo_moves_the_posterior_only_a_little(make_grid):
    grid = make_grid()
    rel = Relative("r", Kin.MOTHER, (Point("sun", 100.0), Point("moon", 200.0, 6.5), Point("saturn", 320.0)))
    shares = infer(grid, [echo_evidence(rel, grid)]).sign_shares()
    assert max(shares.values()) < 0.15  # from 1/12 ≈ 0.083


def test_on_a_real_grid(provider):
    grid = build_grid(
        provider,
        datetime(1995, 6, 14, 21, tzinfo=UTC),
        datetime(1995, 6, 15, 21, tzinfo=UTC),
        *ISTANBUL,
        house_system="placidus",
    )
    assert grid.cusps.shape == (grid.n, 12)
    assert np.allclose(grid.cusps[:, 0], grid.asc)
    assert np.allclose(grid.cusps[:, 9], grid.mc)
    mother = Relative(
        "m",
        Kin.MOTHER,
        relative_points(
            provider, datetime(1965, 3, 11, 22, tzinfo=UTC), datetime(1965, 3, 12, 22, tzinfo=UTC), Kin.MOTHER
        ),
    )
    sibling = Relative(
        "s",
        Kin.SIBLING,
        relative_points(
            provider, datetime(1992, 9, 1, tzinfo=UTC), datetime(1992, 9, 2, tzinfo=UTC), Kin.SIBLING
        ),
    )
    for rel in (mother, sibling):
        ev = echo_evidence(rel, grid)
        assert np.exp(ev.loglik).max() <= 1 + ECHO_BOOST + 1e-9
        assert ev.meta["hits"]
    assert np.allclose(target_longitudes(grid, "dsc"), (grid.asc + 180.0) % 360.0)
    assert MAX_SPREAD > 0
    assert Body.SUN.value == "sun"
