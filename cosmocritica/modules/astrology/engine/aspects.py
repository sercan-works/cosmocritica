"""Aspects within one chart (natal) or between two (synastry, transits)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from cosmocritica.astro.provider import wrap180

from .data.aspects import ANGLES, ASPECTS, ORB_FACTOR, AspectDef
from .zodiac import sign_index


@dataclass(frozen=True)
class Point:
    key: str
    lon: float
    #: Degrees per day. The angles count as fixed (0) in a natal chart.
    speed: float = 0.0


def _sign_distance(a: float, b: float) -> int:
    d = (sign_index(b) - sign_index(a)) % 12
    return min(d, 12 - d)


def aspect_between(a: Point, b: Point, aspects: Sequence[AspectDef] = ASPECTS) -> dict | None:
    """The closest aspect within orb between two points, or None."""
    delta = float(wrap180(b.lon - a.lon))
    separation = abs(delta)
    factor = max(ORB_FACTOR.get(a.key, 1.0), ORB_FACTOR.get(b.key, 1.0))
    best: tuple[float, AspectDef] | None = None
    for aspect in aspects:
        diff = separation - aspect.angle
        if abs(diff) <= aspect.orb * factor and (best is None or abs(diff) < abs(best[0])):
            best = (diff, aspect)
    if best is None:
        return None
    diff, aspect = best
    # The separation's rate of change; the orb shrinks when it moves towards the exact angle.
    separation_rate = (1.0 if delta >= 0 else -1.0) * (b.speed - a.speed)
    whole_signs = aspect.angle / 30.0
    return {
        "a": a.key,
        "b": b.key,
        "aspect": aspect.key,
        "angle": aspect.angle,
        "orb": abs(diff),
        "applying": diff * separation_rate < 0,
        "out_of_sign": (
            _sign_distance(a.lon, b.lon) != int(whole_signs) if whole_signs.is_integer() else None
        ),
        "major": aspect.major,
    }


def find_aspects(
    points: Sequence[Point],
    others: Sequence[Point] | None = None,
    aspects: Sequence[AspectDef] = ASPECTS,
) -> list[dict]:
    """Aspects among ``points``, or between ``points`` and ``others`` when given.

    Within one chart the Ascendant–MC pair is skipped (it is fixed geometry, not an
    aspect). Results are sorted major first, then by orb.
    """
    if others is None:
        pairs = [
            (a, b)
            for i, a in enumerate(points)
            for b in points[i + 1 :]
            if not (a.key in ANGLES and b.key in ANGLES)
        ]
    else:
        pairs = [(a, b) for a in points for b in others]
    found = [hit for a, b in pairs if (hit := aspect_between(a, b, aspects)) is not None]
    return sorted(found, key=lambda h: (not h["major"], h["orb"]))
