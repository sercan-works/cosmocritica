"""Transits: the sky at some moment, read against a natal chart.

* :func:`compute_transits` — every body's position at one moment, the natal house
  it passes through and its aspects to the natal points.
* :func:`transit_timeline` — when the slow movers (Jupiter → Pluto, Chiron) aspect
  the natal planets and angles over a period: the window in orb and the exact
  dates, so a retrograde loop shows up as up to three exact passes.

Orbs are a quarter of the natal ones (``TRANSIT_ASPECTS``), majors only. In every
aspect ``a`` is the transiting body and ``b`` the natal point, which stays fixed,
so "applying" means the transit is still moving towards exact.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from cosmocritica.astro.bodies import WESTERN_BODIES, Body
from cosmocritica.astro.houses import house_of
from cosmocritica.astro.motion import motions
from cosmocritica.astro.provider import EphemerisProvider, NodeMode, wrap180

from .aspects import Point, find_aspects
from .chart import aspect_points, body_positions
from .data.aspects import ANGLES, EXCLUDED_FROM_ASPECTS, ORB_FACTOR, TRANSIT_ASPECTS, AspectDef
from .data.signs import PLANETS

#: Bodies slow enough for a transit to last weeks or months.
SLOW_BODIES: tuple[Body, ...] = (
    Body.JUPITER,
    Body.SATURN,
    Body.URANUS,
    Body.NEPTUNE,
    Body.PLUTO,
    Body.CHIRON,
)
#: Natal points the timeline watches: the ten planets and the angles.
TIMELINE_TARGETS: frozenset[str] = frozenset({*(str(p) for p in PLANETS), *ANGLES})
TIMELINE_DAYS = 365


def natal_points(natal: dict) -> list[Point]:
    """A stored chart's aspect points, fixed in place (speed 0)."""
    return [Point(p.key, p.lon) for p in aspect_points(natal["bodies"], natal["angles"])]


def natal_house(natal: dict, longitude: float) -> int | None:
    houses = natal.get("houses")
    if not houses:
        return None
    return house_of([c["lon"] for c in houses["cusps"]], longitude)


def compute_transits(
    provider: EphemerisProvider,
    natal: dict,
    at_utc: datetime,
    *,
    node_mode: NodeMode = NodeMode.TRUE,
) -> dict:
    from . import ENGINE_VERSION

    jd = provider.to_tt(at_utc)
    bodies = body_positions(motions(provider, jd, WESTERN_BODIES, node_mode), None)
    for body in bodies.values():
        body["house"] = natal_house(natal, body["lon"])
    moving = [
        Point(key, b["lon"], b["speed"]) for key, b in bodies.items() if key not in EXCLUDED_FROM_ASPECTS
    ]
    return {
        "engine_version": ENGINE_VERSION,
        "provider": provider.id,
        "node_mode": str(node_mode),
        "at_utc": at_utc.astimezone(UTC).isoformat(),
        "bodies": bodies,
        "aspects": find_aspects(moving, natal_points(natal), TRANSIT_ASPECTS),
    }


# --- timeline --------------------------------------------------------------------


def _moment(start: datetime, days: float) -> str:
    return (start + timedelta(days=float(days))).isoformat(timespec="minutes")


def _crossing(distance: np.ndarray, i: int, orb: float) -> float:
    """Fractional day between samples ``i`` and ``i + 1`` where |distance| crosses the orb."""
    a, b = abs(distance[i]), abs(distance[i + 1])
    return i + (a - orb) / (a - b) if a != b else float(i)


def _windows(distance: np.ndarray, orb: float) -> list[dict]:
    """Runs of samples within orb, each with its exact passes (sign changes of the distance)."""
    inside = np.abs(distance) <= orb
    if not inside.any():
        return []
    edges = np.flatnonzero(np.diff(np.concatenate(([0], inside.astype(np.int8), [0]))))
    last = len(distance) - 1
    runs = []
    for first, end in zip(edges[::2], edges[1::2] - 1, strict=True):
        closeness = np.abs(distance[first : end + 1])
        nearest = int(closeness.argmin())
        exacts = []
        for i in range(max(first - 1, 0), min(end + 1, last)):
            a, b = distance[i], distance[i + 1]
            # A jump across ±180° is a wrap, not a pass; within orb the steps are small.
            if a * b <= 0 and abs(a - b) < 2 * orb + 1 and a != b:
                exacts.append(i + a / (a - b))
        runs.append(
            {
                "start": float(first) if first == 0 else _crossing(distance, first - 1, orb),
                "end": float(end) if end == last else _crossing(distance, end, orb),
                "starts_before": bool(first == 0),
                "ends_after": bool(end == last),
                "exact": sorted(set(exacts)),
                # Closest approach, for windows without an exact pass in the period.
                "min_orb": 0.0 if exacts else float(closeness[nearest]),
                "miss": None if exacts else _miss(first, end, last, nearest),
            }
        )
    return runs


def _miss(first: int, end: int, last: int, nearest: int) -> str:
    """Why a window has no exact pass: it was exact before the period ("past", separating),
    will be after it ("future", still applying), or the planet stations and turns back."""
    if first == 0 and nearest == 0:
        return "past"
    if end == last and nearest == end - first:
        return "future"
    return "station"


def _sides(aspect: AspectDef) -> tuple[float, ...]:
    return (aspect.angle,) if aspect.angle in (0.0, 180.0) else (aspect.angle, -aspect.angle)


def transit_timeline(
    provider: EphemerisProvider,
    natal: dict,
    start_utc: datetime,
    days: int = TIMELINE_DAYS,
    *,
    bodies: tuple[Body, ...] = SLOW_BODIES,
    node_mode: NodeMode = NodeMode.TRUE,
) -> list[dict]:
    """Slow transits to the natal planets and angles from ``start_utc`` for ``days`` days.

    Sampled daily; window edges and exact passes are interpolated between samples,
    which is well within an hour for planets this slow. Sorted by first exact pass
    (or by start when the transit only comes close).
    """
    start_utc = start_utc.astimezone(UTC)
    jds = provider.to_tt(start_utc) + np.arange(days + 1, dtype=float)
    series = provider.longitudes(jds, bodies, node_mode=node_mode)
    targets = [p for p in natal_points(natal) if p.key in TIMELINE_TARGETS]
    events = []
    for body in bodies:
        lons = np.asarray(series[body], dtype=float)
        for target in targets:
            factor = max(ORB_FACTOR.get(str(body), 1.0), ORB_FACTOR.get(target.key, 1.0))
            for aspect in TRANSIT_ASPECTS:
                orb = aspect.orb * factor
                for side in _sides(aspect):
                    distance = np.asarray(wrap180(lons - (target.lon + side)), dtype=float)
                    for run in _windows(distance, orb):
                        events.append(
                            {
                                "body": str(body),
                                "target": target.key,
                                "aspect": aspect.key,
                                "orb": orb,
                                "start": _moment(start_utc, run["start"]),
                                "end": _moment(start_utc, run["end"]),
                                "starts_before": run["starts_before"],
                                "ends_after": run["ends_after"],
                                "exact": [_moment(start_utc, t) for t in run["exact"]],
                                "min_orb": run["min_orb"],
                                "miss": run["miss"],
                            }
                        )
    return sorted(events, key=lambda e: ((e["exact"] or [e["start"]])[0], e["body"], e["target"]))
