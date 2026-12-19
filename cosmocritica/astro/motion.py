"""Daily motion of chart points: speed in longitude and retrograde status.

Speeds come from a central difference over ±``SPEED_STEP_DAYS`` in one vectorised
provider call. The truncation error is below 1e-5 °/day even for the Moon.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from .bodies import Body
from .provider import EphemerisProvider, NodeMode, wrap180

SPEED_STEP_DAYS = 0.01


@dataclass(frozen=True)
class Motion:
    longitude: float
    #: Degrees per day; negative while retrograde.
    speed: float

    @property
    def retrograde(self) -> bool:
        return self.speed < 0.0


def motions(
    provider: EphemerisProvider,
    jd_tt: float,
    bodies: Iterable[Body],
    node_mode: NodeMode = NodeMode.TRUE,
) -> dict[Body, Motion]:
    """Longitude and speed of each body at ``jd_tt``, in the order given."""
    bodies = tuple(bodies)
    h = SPEED_STEP_DAYS
    lons = provider.longitudes(np.array([jd_tt - h, jd_tt, jd_tt + h]), bodies, node_mode=node_mode)
    out = {}
    for body in bodies:
        before, now, after = lons[body]
        out[body] = Motion(longitude=float(now), speed=float(wrap180(after - before) / (2 * h)))
    return out
