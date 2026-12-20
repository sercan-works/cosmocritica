"""Candidate birth instants: the window cut into evenly spaced slices.

Each slice carries what the birth time decides: the Ascendant and Midheaven, every
body's house, and (for the Moon on an ingress day) its sign. Evidence scores slices;
the posterior is a probability per slice.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property

import numpy as np

from cosmocritica.astro.bodies import WESTERN_BODIES, Body
from cosmocritica.astro.houses import DEFAULT_SYSTEM, HouseSystem
from cosmocritica.astro.provider import EphemerisProvider, NodeMode

from ..data.signs import SIGNS
from ..sampling import sample_window

_SIGN_NAMES = np.array(SIGNS)


def sign_names(longitudes: np.ndarray) -> np.ndarray:
    """Sign key of each ecliptic longitude."""
    return _SIGN_NAMES[(np.floor(np.asarray(longitudes, dtype=float) / 30.0).astype(int)) % 12]


@dataclass(frozen=True, eq=False)
class Grid:
    #: Slice instants (aware, UTC), strictly increasing.
    times_utc: tuple[datetime, ...]
    #: Ascendant and Midheaven longitude per slice.
    asc: np.ndarray
    mc: np.ndarray
    #: Ecliptic longitude and house number (1–12) of each body per slice.
    lons: Mapping[Body, np.ndarray] = field(default_factory=dict)
    houses: Mapping[Body, np.ndarray] = field(default_factory=dict)
    #: The twelve house cusps per slice (``cusps[i, 0]`` starts the 1st house), if computed.
    cusps: np.ndarray | None = None
    #: Requested house system; ``fell_back`` when some slice had to use Porphyry instead.
    house_system: str = str(DEFAULT_SYSTEM)
    fell_back: bool = False

    def __post_init__(self) -> None:
        n = len(self.times_utc)
        if n < 2:
            raise ValueError("A grid needs at least two slices.")
        if any(t.tzinfo is None for t in self.times_utc):
            raise ValueError("Grid times must be timezone-aware.")
        if any(b <= a for a, b in zip(self.times_utc, self.times_utc[1:], strict=False)):
            raise ValueError("Grid times must be strictly increasing.")
        arrays = [self.asc, self.mc, *self.lons.values(), *self.houses.values()]
        if any(len(a) != n for a in arrays):
            raise ValueError("Every per-slice array must have one value per slice.")
        if self.cusps is not None and np.shape(self.cusps) != (n, 12):
            raise ValueError("Cusps must be one row of twelve per slice.")

    @property
    def n(self) -> int:
        return len(self.times_utc)

    @property
    def start_utc(self) -> datetime:
        return self.times_utc[0]

    @property
    def end_utc(self) -> datetime:
        return self.times_utc[-1]

    @property
    def step_minutes(self) -> float:
        return (self.end_utc - self.start_utc).total_seconds() / 60.0 / (self.n - 1)

    @cached_property
    def minutes(self) -> np.ndarray:
        """Minutes from the first slice, per slice."""
        return np.array([(t - self.start_utc).total_seconds() / 60.0 for t in self.times_utc])

    def offset_minutes(self, when: datetime) -> float:
        if when.tzinfo is None:
            raise ValueError("Instants must be timezone-aware.")
        return (when - self.start_utc).total_seconds() / 60.0

    @cached_property
    def asc_sign(self) -> np.ndarray:
        return sign_names(self.asc)

    @cached_property
    def mc_sign(self) -> np.ndarray:
        return sign_names(self.mc)

    def sign(self, body: Body | str) -> np.ndarray:
        return sign_names(self.lons[Body(body)])

    def house(self, body: Body | str) -> np.ndarray:
        return self.houses[Body(body)]


def build_grid(
    provider: EphemerisProvider,
    start_utc: datetime,
    end_utc: datetime,
    latitude: float,
    longitude: float,
    *,
    house_system: HouseSystem = DEFAULT_SYSTEM,
    step_minutes: float = 4.0,
    node_mode: NodeMode = NodeMode.TRUE,
) -> Grid:
    """Slices every ``step_minutes`` (about one degree of Ascendant) across the window."""
    if start_utc.tzinfo is None or end_utc.tzinfo is None:
        raise ValueError("Window bounds must be timezone-aware.")
    if end_utc <= start_utc:
        raise ValueError("The window must end after it starts.")
    samples = sample_window(
        provider,
        start_utc,
        end_utc,
        latitude,
        longitude,
        house_system=house_system,
        step_minutes=step_minutes,
        node_mode=node_mode,
    )
    span = end_utc - start_utc
    last = samples.count - 1
    times = tuple(start_utc + span * (i / last) for i in range(samples.count))
    houses = {
        body: np.array(
            [h.house_of(float(lon)) for h, lon in zip(samples.houses, samples.lons[body], strict=True)],
            dtype=np.int8,
        )
        for body in WESTERN_BODIES
    }
    return Grid(
        times_utc=times,
        asc=np.array([h.asc for h in samples.houses]),
        mc=np.array([h.mc for h in samples.houses]),
        lons=samples.lons,
        houses=houses,
        cusps=np.array([h.cusps for h in samples.houses], dtype=float),
        house_system=str(house_system),
        fell_back=any(h.fell_back for h in samples.houses),
    )
