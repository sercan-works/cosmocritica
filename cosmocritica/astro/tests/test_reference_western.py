"""Western-astrology layer vs an independent Swiss Ephemeris reference (600 samples).

Fixture: tests/fixtures/western_reference.json, produced by
tools/validation/generate_western_reference.py in the isolated AGPL validation venv.
Measured on first run (2026-12-19):

* Sun…Pluto and the Moon ≤ 0.011″; true node ≤ 0.06″; mean node ≤ 0.15″.
* Mean Lilith ≤ 0.83″ (the two libraries use slightly different lunar mean elements).
* Chiron ≤ 0.98″. Swiss Ephemeris' seas_18 orbit is older; against JPL Horizons
  itself we are within 0.37″ (see test_chiron.py).
* Speeds ≤ 8e-5 °/day (Moon), ≤ 1.4e-4 °/day (true node), ≤ 9e-6 °/day otherwise.
  A planet almost behind the Sun differs by up to 1.3″ and 0.01 °/day (solar light
  deflection is modelled differently near the limb).
* House cusps and angles ≤ 0.047″ before 2050. After 2050 Swiss Ephemeris switches to
  a long-term sidereal-time model, shifting RAMC by ~1.9″ and cusps by up to 5.4″
  (0.3 s of birth time).
* Placidus falls back to Porphyry in exactly the same samples (beyond the polar circles).

Thresholds below keep a safety margin.
"""

import json
from pathlib import Path

import numpy as np
import pytest
from skyfield.api import load

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.houses import HouseSystem, compute_houses
from cosmocritica.astro.motion import motions
from cosmocritica.astro.provider import NodeMode, wrap180

pytestmark = pytest.mark.reference

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "western_reference.json"
ARCSEC = 1 / 3600
JD_2050 = 2469807.5

BODIES = [
    "sun",
    "moon",
    "mercury",
    "venus",
    "mars",
    "jupiter",
    "saturn",
    "uranus",
    "neptune",
    "pluto",
    "north_node",
    "chiron",
    "lilith",
]
LONGITUDE_TOLERANCE = {"north_node": 0.2, "chiron": 1.5, "lilith": 1.5}  # arcseconds
DEFAULT_LONGITUDE_TOLERANCE = 0.05
NEAR_SUN_LONGITUDE_TOLERANCE = 6.0  # within 3° of the Sun
SPEED_TOLERANCE = {"moon": 2e-4, "north_node": 5e-4}  # degrees/day
DEFAULT_SPEED_TOLERANCE = 5e-5
NEAR_SUN_SPEED_TOLERANCE = 0.05
HOUSE_TOLERANCE = 0.1  # arcseconds, before 2050
HOUSE_TOLERANCE_AFTER_2050 = 10.0


@pytest.fixture(scope="module")
def samples():
    return json.loads(FIXTURE.read_text())["samples"]


@pytest.fixture(scope="module")
def timescale():
    return load.timescale(builtin=True)


def test_body_longitudes_and_speeds(provider, samples):
    failures = []
    for s in samples:
        got = motions(provider, s["jd_tt"], [Body(b) for b in BODIES])
        sun = got[Body.SUN].longitude
        for name in BODIES:
            ref_lon, ref_speed = s["bodies"][name]
            motion = got[Body(name)]
            near_sun = name not in ("sun", "lilith") and abs(wrap180(motion.longitude - sun)) < 3.0
            lon_tol = (
                NEAR_SUN_LONGITUDE_TOLERANCE
                if near_sun
                else LONGITUDE_TOLERANCE.get(name, DEFAULT_LONGITUDE_TOLERANCE)
            )
            speed_tol = (
                NEAR_SUN_SPEED_TOLERANCE if near_sun else SPEED_TOLERANCE.get(name, DEFAULT_SPEED_TOLERANCE)
            )
            lon_err = abs(wrap180(motion.longitude - ref_lon)) / ARCSEC
            speed_err = abs(motion.speed - ref_speed)
            if lon_err > lon_tol or speed_err > speed_tol:
                failures.append((s["jd_tt"], name, round(lon_err, 4), speed_err))
    assert not failures, failures[:10]


def test_mean_node(provider, samples):
    jds = np.array([s["jd_tt"] for s in samples])
    ref = np.array([s["bodies"]["mean_node"][0] for s in samples])
    got = provider.longitudes(jds, [Body.NORTH_NODE], node_mode=NodeMode.MEAN)[Body.NORTH_NODE]
    assert np.abs(wrap180(got - ref)).max() / ARCSEC < 0.3


@pytest.mark.parametrize("system", list(HouseSystem))
def test_houses(provider, samples, timescale, system):
    failures = []
    for s in samples:
        # Same UT1 as Swiss Ephemeris, whatever the two ΔT models say.
        jd_tt = float(timescale.ut1_jd(s["jd_ut"]).tt)
        houses = compute_houses(provider, jd_tt, s["lat"], s["lon"], system)
        ref = s["houses"][system.value]
        expected_system = system
        if ref is None:  # undefined there: Swiss Ephemeris refuses, we fall back to Porphyry
            ref = s["houses"]["porphyry"]
            expected_system = HouseSystem.PORPHYRY
        tol = HOUSE_TOLERANCE if s["jd_ut"] < JD_2050 else HOUSE_TOLERANCE_AFTER_2050
        errors = [abs(wrap180(a - b)) / ARCSEC for a, b in zip(houses.cusps, ref["cusps"], strict=True)]
        errors += [
            abs(wrap180(houses.asc - ref["asc"])) / ARCSEC,
            abs(wrap180(houses.mc - ref["mc"])) / ARCSEC,
        ]
        if houses.system != expected_system or max(errors) > tol:
            failures.append((s["jd_ut"], s["lat"], str(houses.system), round(max(errors), 4)))
    assert not failures, failures[:10]
