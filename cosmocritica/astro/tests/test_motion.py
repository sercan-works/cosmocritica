from datetime import UTC, datetime

import pytest

from cosmocritica.astro.bodies import WESTERN_BODIES, Body
from cosmocritica.astro.motion import motions
from cosmocritica.astro.provider import NodeMode


def _at(provider, *args):
    return provider.to_tt(datetime(*args, tzinfo=UTC))


@pytest.mark.parametrize(
    ("when", "retrograde"),
    [
        ((2024, 4, 10), True),  # Mercury retrograde 2024-04-01 .. 04-25
        ((2024, 5, 10), False),
        ((2023, 12, 20), True),  # retrograde 2023-12-13 .. 2024-01-01
    ],
)
def test_mercury_retrograde_periods(provider, when, retrograde):
    motion = motions(provider, _at(provider, *when), [Body.MERCURY])[Body.MERCURY]
    assert motion.retrograde is retrograde


def test_luminaries_never_retrograde_and_speeds_are_plausible(provider):
    for month in range(1, 13):
        m = motions(provider, _at(provider, 2025, month, 15), [Body.SUN, Body.MOON, Body.LILITH])
        assert 0.95 < m[Body.SUN].speed < 1.03
        assert 11.5 < m[Body.MOON].speed < 15.5
        assert 0.110 < m[Body.LILITH].speed < 0.113


def test_mean_node_always_retrograde(provider):
    m = motions(provider, _at(provider, 2025, 3, 1), [Body.NORTH_NODE], node_mode=NodeMode.MEAN)
    assert m[Body.NORTH_NODE].speed == pytest.approx(-0.0529, abs=0.0005)


def test_longitude_matches_provider_and_order_is_kept(provider):
    jd = _at(provider, 1985, 6, 15, 11, 30)
    result = motions(provider, jd, WESTERN_BODIES)
    assert tuple(result) == WESTERN_BODIES
    direct = provider.longitudes(jd, WESTERN_BODIES)
    for body, motion in result.items():
        assert motion.longitude == pytest.approx(direct[body], abs=1e-9)
