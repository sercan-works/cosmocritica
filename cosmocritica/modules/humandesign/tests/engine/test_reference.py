"""Skyfield/DE440s engine vs an independent Swiss Ephemeris reference (1000 samples).

Fixture: tests/fixtures/reference_activations.json, produced by
tools/validation/generate_reference.py in the isolated AGPL validation venv.
Measured on first run (2026-12-07): same-instant differences are milliarcseconds,
except ≤ 4.6″ for planets in conjunction with the Sun (solar light deflection is
modelled differently near the limb). Thresholds below keep a safety margin.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.provider import wrap180
from cosmocritica.astro.skyfield_provider import KERNEL_FILENAME, SkyfieldProvider
from cosmocritica.modules.humandesign.engine.activation import (
    activation_from_longitude,
    distance_to_boundary_deg,
)
from cosmocritica.modules.humandesign.engine.positions import design_jd

pytestmark = pytest.mark.reference

ROOT = Path(__file__).resolve().parents[5]
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "reference_activations.json"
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
]
ARCSEC = 1 / 3600

TOLERANCE = {"moon": 0.5 * ARCSEC, "north_node": 0.5 * ARCSEC}
PLANET_TOLERANCE = 1.0 * ARCSEC
NEAR_SUN_TOLERANCE = 6.0 * ARCSEC  # within 3° of the Sun


@pytest.fixture(scope="module")
def provider():
    kernel = ROOT / "var" / "ephemeris" / KERNEL_FILENAME
    if not kernel.exists():
        pytest.skip("ephemeris missing")
    return SkyfieldProvider(kernel)


@pytest.fixture(scope="module")
def samples():
    return json.loads(FIXTURE.read_text())["samples"]


def _ours(provider, jds):
    return provider.longitudes(np.asarray(jds), [Body(b) for b in BODIES])


@pytest.mark.parametrize(("side", "jd_key"), [("p", "jd_tt"), ("d", "design_jd_tt")])
def test_positions_match_at_the_same_instant(provider, samples, side, jd_key):
    ours = _ours(provider, [s[jd_key] for s in samples])
    sun_ref = np.array([s[side]["sun"] for s in samples])
    for body in BODIES:
        ref = np.array([s[side][body] for s in samples])
        diff = np.abs(wrap180(ours[Body(body)] - ref))
        if body in TOLERANCE:
            limit = np.full_like(diff, TOLERANCE[body])
        else:
            near_sun = np.abs(wrap180(ref - sun_ref)) < 3.0
            limit = np.where(near_sun, NEAR_SUN_TOLERANCE, PLANET_TOLERANCE)
        worst = int(np.argmax(diff - limit))
        assert np.all(diff <= limit), (
            f"{side}:{body} off by {diff[worst] / ARCSEC:.3f}″ at {samples[worst]['utc']}"
        )


def test_design_moment_matches(provider, samples):
    ours = design_jd(provider, np.array([s["jd_tt"] for s in samples]))
    ref = np.array([s["design_jd_tt"] for s in samples])
    assert np.max(np.abs(ours - ref)) * 86400 < 1.0


def test_civil_time_conversion_matches_for_historical_dates(provider, samples):
    past = [s for s in samples if datetime.fromisoformat(s["utc"]) < datetime(2026, 1, 1, tzinfo=UTC)]
    assert len(past) > 500
    diffs = [abs(provider.to_tt(datetime.fromisoformat(s["utc"])) - s["jd_tt"]) * 86400 for s in past]
    assert max(diffs) < 1.0


@pytest.mark.parametrize("level", ["gate", "line", "color", "tone"])
def test_discrete_activations_match_away_from_boundaries(provider, samples, level):
    checked = mismatched = 0
    for side, jd_key in (("p", "jd_tt"), ("d", "design_jd_tt")):
        ours = _ours(provider, [s[jd_key] for s in samples])
        for body in BODIES:
            for i, s in enumerate(samples):
                ref_lon = s[side][body]
                if distance_to_boundary_deg(ref_lon, level) < 10 * ARCSEC:
                    continue  # knife-edge: either answer is defensible
                checked += 1
                a = activation_from_longitude(body, float(ours[Body(body)][i]))
                b = activation_from_longitude(body, ref_lon)
                if getattr(a, level) != getattr(b, level) or a.gate != b.gate:
                    mismatched += 1
    assert checked > 15_000  # 22k activations minus knife-edge ones
    assert mismatched == 0
