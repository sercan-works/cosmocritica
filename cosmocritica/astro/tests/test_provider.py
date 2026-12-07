from datetime import UTC, datetime

import numpy as np
import pytest

from cosmocritica.astro.bodies import HD_BODIES, Body
from cosmocritica.astro.provider import NodeMode, OutOfRangeError, wrap180
from cosmocritica.astro.skyfield_provider import mean_node_longitude
from cosmocritica.astro.solver import solve_longitude


def test_march_2024_equinox_time(provider):
    # Published equinox: 2024-03-20 03:06 UTC.
    guess = provider.to_tt(datetime(2024, 3, 19, tzinfo=UTC))
    jd = solve_longitude(provider.sun_longitude, 0.0, guess)
    instant = provider.to_utc(jd)
    expected = datetime(2024, 3, 20, 3, 6, tzinfo=UTC)
    assert abs((instant - expected).total_seconds()) < 120


def test_all_thirteen_hd_bodies_and_opposites(provider):
    jd = provider.to_tt(datetime(1985, 6, 15, 11, 30, tzinfo=UTC))
    lons = provider.longitudes(jd, HD_BODIES)
    assert set(lons) == set(HD_BODIES)
    assert all(0.0 <= v < 360.0 for v in lons.values())
    assert wrap180(lons[Body.EARTH] - lons[Body.SUN] - 180.0) == pytest.approx(0.0, abs=1e-9)
    assert wrap180(lons[Body.SOUTH_NODE] - lons[Body.NORTH_NODE] - 180.0) == pytest.approx(0.0, abs=1e-9)


def test_true_node_oscillates_around_mean_node(provider):
    # Sample a full nodal-oscillation period; the difference stays within ~1.8°.
    jds = provider.to_tt(datetime(2000, 1, 1, tzinfo=UTC)) + np.arange(0, 400, 3.0)
    true_node = provider.longitudes(jds, [Body.NORTH_NODE])[Body.NORTH_NODE]
    diff = np.abs(wrap180(true_node - mean_node_longitude(jds)))
    assert diff.max() < 1.8
    assert diff.max() > 0.5  # it really is the osculating node, not the mean one


def test_mean_node_mode(provider):
    jd = provider.to_tt(datetime(2010, 1, 1, tzinfo=UTC))
    lons = provider.longitudes(jd, [Body.NORTH_NODE], node_mode=NodeMode.MEAN)
    assert lons[Body.NORTH_NODE] == pytest.approx(float(mean_node_longitude(jd)))


def test_vectorised_matches_scalar(provider):
    base = provider.to_tt(datetime(1999, 8, 11, 11, 3, tzinfo=UTC))
    jds = base + np.array([0.0, 0.25, 0.5])
    many = provider.longitudes(jds, [Body.MOON, Body.MARS])
    for i, jd in enumerate(jds):
        one = provider.longitudes(float(jd), [Body.MOON, Body.MARS])
        assert many[Body.MOON][i] == pytest.approx(one[Body.MOON], abs=1e-9)
        assert many[Body.MARS][i] == pytest.approx(one[Body.MARS], abs=1e-9)


def test_utc_tt_round_trip(provider):
    when = datetime(1975, 2, 3, 4, 5, 6, tzinfo=UTC)
    back = provider.to_utc(provider.to_tt(when))
    assert abs((back - when).total_seconds()) < 1e-3


def test_naive_datetimes_rejected(provider):
    with pytest.raises(ValueError, match="Naive"):
        provider.to_tt(datetime(2000, 1, 1))


@pytest.mark.parametrize("year", [1840, 2155])
def test_out_of_range(provider, year):
    jd = 2451545.0 + (year - 2000) * 365.25
    with pytest.raises(OutOfRangeError):
        provider.longitudes(jd, [Body.SUN])


def test_vectorised_solver(provider):
    base = provider.to_tt(datetime(2001, 1, 1, tzinfo=UTC))
    targets = np.array([10.0, 100.0, 250.0])
    guesses = base + (targets - provider.sun_longitude(base)) % 360 / 0.9856
    jds = solve_longitude(provider.sun_longitude, targets, guesses)
    assert np.allclose(wrap180(provider.sun_longitude(jds) - targets), 0.0, atol=1e-7)


def test_pre_1972_civil_time_is_read_as_ut1(provider):
    # 1900: ΔT ≈ −2.7 s. Reading the clock as UTC would add the 1972 offset (42.184 s).
    jd = provider.to_tt(datetime(1900, 1, 1, tzinfo=UTC))
    ut_jd = 2415020.5
    delta_t = (jd - ut_jd) * 86400
    assert -4.0 < delta_t < -1.5
    assert abs((provider.to_utc(jd) - datetime(1900, 1, 1, tzinfo=UTC)).total_seconds()) < 1e-3
