"""Sample the sky across a time window at one place: the base of the window scans.

Both :func:`~.uncertainty.scan_window` (what changes inside an uncertain window) and
the birth-time rectification grid read the same evenly spaced instants, so they agree
on every sample.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from cosmocritica.astro.bodies import WESTERN_BODIES, Body
from cosmocritica.astro.houses import DEFAULT_SYSTEM, Houses, HouseSystem, houses_from_ramc
from cosmocritica.astro.provider import EphemerisProvider, NodeMode, normalize


@dataclass(frozen=True, eq=False)
class WindowSamples:
    """Evenly spaced instants from the window's start to its end, both included."""

    #: TT Julian dates.
    jds: np.ndarray
    #: Ecliptic longitude of every Western body at each instant.
    lons: dict[Body, np.ndarray]
    #: House cusps and angles at each instant.
    houses: tuple[Houses, ...]

    @property
    def count(self) -> int:
        return len(self.jds)


def sample_window(
    provider: EphemerisProvider,
    start_utc: datetime,
    end_utc: datetime,
    latitude: float,
    longitude: float,
    *,
    house_system: HouseSystem = DEFAULT_SYSTEM,
    step_minutes: float = 4.0,
    node_mode: NodeMode = NodeMode.TRUE,
) -> WindowSamples:
    start, end = provider.to_tt(start_utc), provider.to_tt(end_utc)
    # The small epsilon keeps float noise (119.99999… minutes) from dropping the last sample.
    count = max(2, int((end - start) * 1440 / step_minutes + 1e-6) + 1)
    jds = np.linspace(start, end, count)
    lons = provider.longitudes(jds, WESTERN_BODIES, node_mode=node_mode)
    ramcs = normalize(np.asarray(provider.sidereal_time(jds)) + longitude)
    obliquities = np.asarray(provider.true_obliquity(jds))
    houses = tuple(
        houses_from_ramc(float(ramcs[i]), float(obliquities[i]), latitude, house_system) for i in range(count)
    )
    return WindowSamples(
        jds=jds,
        lons={body: np.asarray(lons[body], dtype=float) for body in WESTERN_BODIES},
        houses=houses,
    )
