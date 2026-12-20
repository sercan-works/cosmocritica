"""Family echo: a relative's planets on the candidate angles.

A traditional rectification hint: a parent's Sun, Moon or Saturn often sits on the
child's Ascendant–Descendant or Midheaven–Imum Coeli axis; a spouse's on the 1st–7th
axis, a child's on the 5th–11th, a sibling's on the 3rd–9th. Whether it works is
unproven, so the effect is mild (at most 1.5 : 1 for a parent, less for others) and
calibration will tune or retire it.

A birth date alone fixes the Sun to about half a degree but the Moon only to its day's
13°, so each point carries a *spread*: the half-width of the arc it may occupy. A
point known less precisely gives a weaker hit over a wider stretch rather than a
strong one, so vagueness never buys evidence. A relative's own Ascendant and Midheaven
count only when their time and place pin them to within ``MAX_SPREAD``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

import numpy as np

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.houses import DEFAULT_SYSTEM, HouseSystem, houses_from_ramc
from cosmocritica.astro.provider import EphemerisProvider, NodeMode, normalize, wrap180

from ..data.signs import SIGNS
from .evidence import Evidence
from .grid import Grid


class Kin(StrEnum):
    MOTHER = "mother"
    FATHER = "father"
    SIBLING = "sibling"
    SPOUSE = "spouse"
    CHILD = "child"


class Target(StrEnum):
    """A point of the person's chart that a relative's planet can fall on."""

    ASC = "asc"
    DSC = "dsc"
    MC = "mc"
    IC = "ic"
    C3 = "c3"
    C9 = "c9"
    C5 = "c5"
    C11 = "c11"


#: The relative's planets that count, by kinship.
KIN_BODIES: Mapping[Kin, tuple[Body, ...]] = {
    Kin.MOTHER: (Body.SUN, Body.MOON, Body.SATURN),
    Kin.FATHER: (Body.SUN, Body.MOON, Body.SATURN),
    Kin.SPOUSE: (Body.SUN, Body.MOON, Body.VENUS),
    Kin.CHILD: (Body.SUN, Body.MOON),
    Kin.SIBLING: (Body.SUN, Body.MOON),
}
#: Where in the person's chart they count.
KIN_TARGETS: Mapping[Kin, tuple[Target, ...]] = {
    Kin.MOTHER: (Target.ASC, Target.DSC, Target.MC, Target.IC),
    Kin.FATHER: (Target.ASC, Target.DSC, Target.MC, Target.IC),
    Kin.SPOUSE: (Target.ASC, Target.DSC),
    Kin.CHILD: (Target.C5, Target.C11),
    Kin.SIBLING: (Target.C3, Target.C9),
}
#: How much each kinship's echo is worth, relative to a parent's.
KIN_WEIGHT: Mapping[Kin, float] = {
    Kin.MOTHER: 1.0,
    Kin.FATHER: 1.0,
    Kin.SPOUSE: 0.6,
    Kin.CHILD: 0.5,
    Kin.SIBLING: 0.4,
}
#: A parent's exact hit multiplies a slice's odds by ``1 + ECHO_BOOST``.
ECHO_BOOST = 0.5
#: Orb (degrees) of an exactly known point; a spread widens it and lowers the peak.
ORB_DEGREES = 3.0
#: Points known less precisely than this (half-width, degrees) are left out.
MAX_SPREAD = 10.0
#: The relative's sky is sampled this often (hours) to find how far each point moves.
SAMPLE_HOURS = 2.0
#: A hit "belongs" to the rising signs of the slices where it reaches this share of its peak.
STRONG_SHARE = 0.5
#: The relative's own angles, as point names.
ANGLE_POINTS = ("asc", "mc")

_CUSP_INDEX = {Target.C3: 2, Target.C5: 4, Target.C9: 8, Target.C11: 10}


@dataclass(frozen=True)
class Point:
    """Where one of a relative's points lies: ``lon`` ± ``spread`` degrees."""

    name: str
    lon: float
    spread: float = 0.0

    def __post_init__(self) -> None:
        if self.name not in {b.value for b in Body} | set(ANGLE_POINTS):
            raise ValueError(f"Unknown point {self.name!r}.")
        if not math.isfinite(self.lon):
            raise ValueError("A point needs a finite longitude.")
        if not (math.isfinite(self.spread) and 0.0 <= self.spread <= 180.0):
            raise ValueError("A point's spread must be between 0 and 180 degrees.")
        object.__setattr__(self, "lon", float(normalize(self.lon)))

    def to_dict(self) -> dict:
        return {"name": self.name, "lon": round(self.lon, 4), "spread": round(self.spread, 4)}

    @classmethod
    def from_dict(cls, data: Mapping) -> Point:
        return cls(name=data["name"], lon=float(data["lon"]), spread=float(data.get("spread", 0.0)))


@dataclass(frozen=True)
class Relative:
    """A relative as the engine sees them: kinship and point positions (no date, no name)."""

    key: str
    kin: Kin
    points: tuple[Point, ...]

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("A relative needs a key.")
        object.__setattr__(self, "kin", Kin(self.kin))
        object.__setattr__(self, "points", tuple(self.points))
        names = [p.name for p in self.points]
        if len(names) != len(set(names)):
            raise ValueError("A relative's points must be distinct.")

    def to_dict(self) -> dict:
        return {"key": self.key, "kin": self.kin.value, "points": [p.to_dict() for p in self.points]}

    @classmethod
    def from_dict(cls, data: Mapping) -> Relative:
        return cls(key=data["key"], kin=data["kin"], points=tuple(Point.from_dict(p) for p in data["points"]))


def arc_span(lons: Sequence[float] | np.ndarray) -> tuple[float, float]:
    """Midpoint and half-width of the arc a path of longitudes covers (steps under 180°)."""
    lons = np.asarray(lons, dtype=float)
    path = lons[0] + np.concatenate([[0.0], np.cumsum(wrap180(np.diff(lons)))])
    low, high = float(path.min()), float(path.max())
    return float(normalize((low + high) / 2.0)), (high - low) / 2.0


def relative_points(
    provider: EphemerisProvider,
    start_utc: datetime,
    end_utc: datetime,
    kin: Kin | str,
    *,
    latitude: float | None = None,
    longitude: float | None = None,
    house_system: HouseSystem = DEFAULT_SYSTEM,
    node_mode: NodeMode = NodeMode.TRUE,
) -> tuple[Point, ...]:
    """A relative's points from when they may have been born (one instant, or a window).

    Give the birthplace to add their Ascendant and Midheaven, kept only if the window is
    short enough to pin them (``MAX_SPREAD``).
    """
    if start_utc.tzinfo is None or end_utc.tzinfo is None:
        raise ValueError("Times must be timezone-aware.")
    if end_utc < start_utc:
        raise ValueError("The window must not end before it starts.")
    kin = Kin(kin)
    hours = (end_utc - start_utc).total_seconds() / 3600.0
    count = 1 if hours == 0 else max(2, math.ceil(hours / SAMPLE_HOURS) + 1)
    jds = np.linspace(provider.to_tt(start_utc), provider.to_tt(end_utc), count)
    bodies = KIN_BODIES[kin]
    lons = provider.longitudes(jds, bodies, node_mode=node_mode)
    points = [Point(body.value, *arc_span(np.atleast_1d(lons[body]))) for body in bodies]
    if latitude is not None and longitude is not None:
        ramcs = np.atleast_1d(normalize(np.asarray(provider.sidereal_time(jds)) + longitude))
        obliquities = np.atleast_1d(np.asarray(provider.true_obliquity(jds)))
        houses = [
            houses_from_ramc(float(r), float(o), latitude, house_system)
            for r, o in zip(ramcs, obliquities, strict=True)
        ]
        for name, values in (("asc", [h.asc for h in houses]), ("mc", [h.mc for h in houses])):
            mid, half = arc_span(values)
            if half <= MAX_SPREAD:
                points.append(Point(name, mid, half))
    return tuple(points)


def target_longitudes(grid: Grid, target: Target | str) -> np.ndarray:
    """Longitude of one of the person's points at every slice."""
    target = Target(target)
    if target is Target.ASC:
        return grid.asc
    if target is Target.DSC:
        return normalize(grid.asc + 180.0)
    if target is Target.MC:
        return grid.mc
    if target is Target.IC:
        return normalize(grid.mc + 180.0)
    if grid.cusps is None:
        raise ValueError("This grid has no house cusps.")
    return grid.cusps[:, _CUSP_INDEX[target]]


def closeness(distance: np.ndarray, spread: float, orb: float = ORB_DEGREES) -> np.ndarray:
    """0–1 per slice: how squarely a point (± spread) sits on a target at that distance.

    The orb widens by the spread and the peak drops by the same ratio, so a vaguely
    known point gives a weaker, wider hit instead of a stronger one.
    """
    wide = orb + spread
    return (orb / wide) * np.clip(1.0 - np.asarray(distance) / wide, 0.0, 1.0)


def echo_evidence(relative: Relative, grid: Grid) -> Evidence:
    """Slices where the relative's points fall on the person's chart, mildly favoured.

    Several hits at once combine like independent chances (``1 − Π(1 − k)``). ``meta``
    lists every hit with the rising signs it supports, for the explanation.
    """
    miss = np.ones(grid.n)
    hits = []
    for point in relative.points:
        for target in KIN_TARGETS[relative.kin]:
            distance = np.abs(wrap180(target_longitudes(grid, target) - point.lon))
            k = closeness(distance, point.spread)
            peak = float(k.max())
            if peak <= 0.0:
                continue
            miss *= 1.0 - k
            strong = grid.asc_sign[k >= STRONG_SHARE * peak]
            hits.append(
                {
                    "point": point.name,
                    "target": target.value,
                    "peak": round(peak, 3),
                    "signs": sorted(set(strong.tolist()), key=SIGNS.index),
                }
            )
    together = 1.0 - miss
    loglik = np.log1p(ECHO_BOOST * KIN_WEIGHT[relative.kin] * together)
    hits.sort(key=lambda h: -h["peak"])
    return Evidence(
        key=f"family:{relative.key}",
        kind="family",
        loglik=loglik,
        meta={"kin": relative.kin.value, "hits": hits},
    )
