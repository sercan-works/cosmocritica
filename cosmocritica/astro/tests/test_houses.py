from datetime import UTC, datetime

import numpy as np
import pytest

from cosmocritica.astro.houses import (
    HouseSystem,
    PolarLatitudeError,
    angles,
    compute_houses,
    houses_from_ramc,
    placidus_cusps,
)
from cosmocritica.astro.provider import wrap180

EPS = 23.4367


def _ecliptic_of_ra(ra: float) -> float:
    r, e = np.radians([ra, EPS])
    return float(np.degrees(np.arctan2(np.sin(r), np.cos(r) * np.cos(e))) % 360.0)


def _assert_angle(actual: float, expected: float, tol: float = 1e-9) -> None:
    assert abs(wrap180(actual - expected)) < tol


def test_angles_on_the_equator_at_ramc_zero():
    asc, mc = angles(0.0, EPS, 0.0)
    _assert_angle(mc, 0.0)
    _assert_angle(asc, 90.0)


@pytest.mark.parametrize("ramc", [0.0, 37.0, 151.0, 268.5, 333.0])
def test_placidus_on_the_equator_divides_right_ascension_evenly(ramc):
    # At latitude 0 every semi-arc is 90°, so cusp k sits at RA = RAMC + 90° + 30°·(k−1).
    houses = houses_from_ramc(ramc, EPS, 0.0)
    for k, cusp in enumerate(houses.cusps):
        _assert_angle(cusp, _ecliptic_of_ra(ramc + 90.0 + 30.0 * k), 1e-8)


@pytest.mark.parametrize("system", list(HouseSystem))
@pytest.mark.parametrize(("ramc", "latitude"), [(12.0, 41.0), (200.0, -33.9), (300.0, 59.9), (95.0, 66.0)])
def test_cusps_are_ordered_and_opposite(system, ramc, latitude):
    houses = houses_from_ramc(ramc, EPS, latitude, system)
    assert houses.system == system
    widths = [(houses.cusps[(i + 1) % 12] - houses.cusps[i]) % 360.0 for i in range(12)]
    assert all(w > 0 for w in widths)
    assert sum(widths) == pytest.approx(360.0)
    for i in range(6):
        _assert_angle(houses.cusps[i + 6], houses.cusps[i] + 180.0)


@pytest.mark.parametrize("system", [HouseSystem.PLACIDUS, HouseSystem.PORPHYRY])
def test_quadrant_systems_put_the_angles_on_cusps(system):
    houses = houses_from_ramc(123.4, EPS, 52.5, system)
    _assert_angle(houses.cusps[0], houses.asc)
    _assert_angle(houses.cusps[9], houses.mc)


def test_porphyry_trisects_each_quadrant():
    houses = houses_from_ramc(77.0, EPS, 48.0, HouseSystem.PORPHYRY)
    upper = (houses.asc - houses.mc) % 360.0
    _assert_angle(houses.cusps[10], houses.mc + upper / 3)
    _assert_angle(houses.cusps[11], houses.mc + 2 * upper / 3)


def test_equal_and_whole_sign():
    equal = houses_from_ramc(10.0, EPS, 40.0, HouseSystem.EQUAL)
    for k, cusp in enumerate(equal.cusps):
        _assert_angle(cusp, equal.asc + 30.0 * k)
    whole = houses_from_ramc(10.0, EPS, 40.0, HouseSystem.WHOLE_SIGN)
    assert whole.cusps[0] == pytest.approx(equal.asc - equal.asc % 30.0)
    assert all(c % 30.0 == pytest.approx(0.0, abs=1e-9) for c in whole.cusps)
    assert whole.house_of(whole.asc) == 1


def test_placidus_falls_back_to_porphyry_beyond_the_polar_circles():
    with pytest.raises(PolarLatitudeError):
        placidus_cusps(40.0, EPS, 70.0)
    houses = houses_from_ramc(40.0, EPS, 70.0)
    assert houses.requested == HouseSystem.PLACIDUS
    assert houses.system == HouseSystem.PORPHYRY
    assert houses.fell_back
    assert houses.cusps == houses_from_ramc(40.0, EPS, 70.0, HouseSystem.PORPHYRY).cusps


@pytest.mark.parametrize("latitude", [70.0, -75.0, 80.0])
def test_polar_ascendant_always_follows_the_mc(latitude):
    for ramc in np.arange(0.0, 360.0, 7.5):
        asc, mc = angles(float(ramc), EPS, latitude)
        assert (asc - mc) % 360.0 < 180.0


def test_house_of():
    houses = houses_from_ramc(250.0, EPS, 41.0)
    for k, cusp in enumerate(houses.cusps):
        assert houses.house_of(cusp) == k + 1
        middle = cusp + ((houses.cusps[(k + 1) % 12] - cusp) % 360.0) / 2
        assert houses.house_of(middle % 360.0) == k + 1


def test_to_dict_round_trips_the_numbers():
    houses = houses_from_ramc(250.0, EPS, 41.0)
    data = houses.to_dict()
    assert data["system"] == "placidus"
    assert data["cusps"] == list(houses.cusps)
    assert data["asc"] == houses.asc


def test_compute_houses_istanbul(provider):
    # 2024-01-01 12:00 UTC, Istanbul: Ascendant ≈ 0°29′ Gemini, MC ≈ 7°13′ Aquarius.
    jd = provider.to_tt(datetime(2024, 1, 1, 12, tzinfo=UTC))
    houses = compute_houses(provider, jd, 41.0082, 28.9784)
    assert houses.asc == pytest.approx(60.49, abs=0.02)
    assert houses.mc == pytest.approx(307.22, abs=0.02)
    assert houses.system == HouseSystem.PLACIDUS


@pytest.mark.parametrize(("lat", "lon"), [(91.0, 0.0), (0.0, 181.0)])
def test_compute_houses_rejects_bad_coordinates(provider, lat, lon):
    with pytest.raises(ValueError, match="Latitude"):
        compute_houses(provider, 2451545.0, lat, lon)
