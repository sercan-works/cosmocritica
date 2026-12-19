"""Ephemeris provider contract."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

import numpy as np

from .bodies import Body


class NodeMode(StrEnum):
    TRUE = "true"  # osculating lunar node (Human Design convention)
    MEAN = "mean"  # mean node, referred like every other body to the true equinox of date


class OutOfRangeError(ValueError):
    """The requested instant lies outside the ephemeris' supported span."""


@runtime_checkable
class EphemerisProvider(Protocol):
    """Source of tropical, geocentric, apparent ecliptic longitudes (degrees, 0–360).

    Time is exchanged as Terrestrial Time Julian dates (floats or numpy arrays) so
    that root finders can do arithmetic on it; ``to_tt`` / ``to_utc`` convert at the
    boundaries.
    """

    id: str

    def to_tt(self, when: datetime) -> float: ...

    def to_utc(self, jd_tt: float) -> datetime: ...

    def check_range(self, jd_tt: float | np.ndarray) -> None: ...

    def longitudes(
        self,
        jd_tt: float | np.ndarray,
        bodies: Iterable[Body],
        node_mode: NodeMode = NodeMode.TRUE,
    ) -> dict[Body, float | np.ndarray]: ...

    def sun_longitude(self, jd_tt: float | np.ndarray) -> float | np.ndarray: ...

    def true_obliquity(self, jd_tt: float | np.ndarray) -> float | np.ndarray:
        """Obliquity of the true ecliptic of date (degrees), nutation included."""
        ...

    def sidereal_time(self, jd_tt: float | np.ndarray) -> float | np.ndarray:
        """Greenwich apparent sidereal time (degrees, 0–360)."""
        ...


def normalize(deg: float | np.ndarray) -> float | np.ndarray:
    """Wrap degrees into [0, 360)."""
    return np.mod(deg, 360.0)


def wrap180(deg: float | np.ndarray) -> float | np.ndarray:
    """Wrap a degree difference into [-180, 180)."""
    return np.mod(np.asarray(deg) + 180.0, 360.0) - 180.0


def opposite(deg: float | np.ndarray) -> float | np.ndarray:
    return normalize(np.asarray(deg) + 180.0)


def as_array(values: float | Sequence[float] | np.ndarray) -> np.ndarray:
    return np.atleast_1d(np.asarray(values, dtype=float))
