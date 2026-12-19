"""Chiron table: interpolation sanity and an end-to-end check against JPL Horizons.

Fixture tests/fixtures/chiron_horizons.json holds Horizons' own apparent geocentric
ecliptic longitudes (quantity 31), produced by tools/data/build_chiron_table.py.
Horizons refers them to the IAU 1976/1980 precession-nutation, Skyfield to IAU 2006/2000A;
that alone drifts linearly by ≈ −0.22″/century (0.37″ at 1851). The rest is < 0.08″.
"""

import json
from pathlib import Path

import numpy as np
import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.chiron import ChironTable
from cosmocritica.astro.provider import OutOfRangeError, wrap180

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "chiron_horizons.json"


@pytest.fixture(scope="module")
def table():
    return ChironTable()


def test_table_covers_the_de440s_span(table, provider):
    start, end = table.range_tdb
    de_start, de_end = provider.valid_range_tt
    assert start < de_start - 1
    assert end > de_end + 1
    assert "JPL#" in table.meta["target"]


def test_interpolation_reproduces_grid_states(table):
    for i in (0, 1, 1000, len(table.pos) - 1):
        pos, vel = table.state(table.jd0 + i * table.step)
        np.testing.assert_allclose(pos, table.pos[i], rtol=0, atol=1e-13)
        np.testing.assert_allclose(vel, table.vel[i], rtol=0, atol=1e-13)


def test_interpolated_velocity_is_the_derivative_of_position(table):
    jd, h = 2451000.3, 0.05
    (p_minus, _), (p_plus, _) = table.state(jd - h), table.state(jd + h)
    _, vel = table.state(jd)
    np.testing.assert_allclose(vel, (p_plus - p_minus) / (2 * h), rtol=1e-7)


def test_vector_shapes(table):
    pos, vel = table.state(np.array([2451000.0, 2452000.0, 2453000.0]))
    assert pos.shape == vel.shape == (3, 3)
    pos, vel = table.state(2451000.0)
    assert pos.shape == vel.shape == (3,)


def test_out_of_range(table):
    start, end = table.range_tdb
    with pytest.raises(OutOfRangeError):
        table.state(start - 1)
    with pytest.raises(OutOfRangeError):
        table.state(end + 1)


@pytest.mark.reference
def test_apparent_longitude_matches_horizons(provider):
    samples = json.loads(FIXTURE.read_text())["samples"]
    jds = np.array([s["jd_tt"] for s in samples])
    expected = np.array([s["lon"] for s in samples])
    diff = wrap180(provider.longitudes(jds, [Body.CHIRON])[Body.CHIRON] - expected) * 3600
    assert np.abs(diff).max() < 0.5
