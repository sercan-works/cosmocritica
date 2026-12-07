"""Cosmo Critica's own bodygraph layout (pure data + geometry helpers).

Coordinates are in a 420 × 760 viewBox. The *topology* (nine centres, which gate
sits in which centre, which gates form a channel) is the Human Design system
itself; the drawing — shapes, positions, routing — is original to this project.

Every gate has an *anchor* on its centre's outline, where its half-channels start,
and a *badge* inside the centre for its number. Channels are polylines from anchor
to anchor (optionally through waypoints to avoid crossing other centres) and are
split at their length midpoint into two halves, one per gate, so a single active
gate ("hanging gate") lights up exactly its half.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from functools import cache

from ..engine.graph import channel_index

Point = tuple[float, float]

VIEWBOX = (0, 0, 420, 760)
BADGE_RADIUS = 7.5
CHANNEL_WIDTH = 7.0

CENTER_SHAPES: dict[str, tuple[Point, ...]] = {
    "head": ((210, 18), (260, 98), (160, 98)),
    "ajna": ((160, 118), (260, 118), (210, 198)),
    "throat": ((160, 225), (260, 225), (260, 325), (160, 325)),
    "g": ((210, 355), (265, 410), (210, 465), (155, 410)),
    "heart": ((262, 450), (322, 414), (320, 488)),
    "spleen": ((30, 470), (125, 540), (30, 610)),
    "solar_plexus": ((390, 470), (390, 610), (295, 540)),
    "sacral": ((160, 505), (260, 505), (260, 605), (160, 605)),
    "root": ((160, 640), (260, 640), (260, 740), (160, 740)),
}

# Rounded corner radius per centre (squares look softer; triangles stay crisp).
CENTER_CORNER = {"throat": 10, "sacral": 10, "root": 10, "g": 6}


def _lerp(a: Point, b: Point, t: float) -> Point:
    return (round(a[0] + (b[0] - a[0]) * t, 2), round(a[1] + (b[1] - a[1]) * t, 2))


def _mirror(p: Point) -> Point:
    return (420 - p[0], p[1])


# gate → (anchor on the outline, badge centre inside)
_SPLEEN_UPPER = ((30, 470), (125, 540))
_SPLEEN_LOWER = ((125, 540), (30, 610))
_SPLEEN = {
    48: (_lerp(*_SPLEEN_UPPER, 0.2), (41.9, 493.7)),
    57: (_lerp(*_SPLEEN_UPPER, 0.45), (65.6, 511.2)),
    44: (_lerp(*_SPLEEN_UPPER, 0.7), (89.4, 528.7)),
    50: ((125, 540), (106, 540)),
    32: (_lerp(*_SPLEEN_LOWER, 0.3), (89.4, 551.3)),
    28: (_lerp(*_SPLEEN_LOWER, 0.55), (65.6, 568.8)),
    18: (_lerp(*_SPLEEN_LOWER, 0.8), (41.9, 586.3)),
}
# The solar plexus mirrors the spleen.
_SP_MIRROR = {36: 48, 22: 57, 37: 44, 6: 50, 49: 32, 55: 28, 30: 18}

GATE_POSITIONS: dict[int, tuple[Point, Point]] = {
    # head
    64: ((185, 98), (185, 84)), 61: ((210, 98), (210, 84)), 63: ((235, 98), (235, 84)),
    # ajna
    47: ((185, 118), (185, 132)), 24: ((210, 118), (210, 132)), 4: ((235, 118), (235, 132)),
    17: ((190, 166), (198, 156)), 43: ((210, 198), (210, 178)), 11: ((230, 166), (222, 156)),
    # throat
    62: ((190, 225), (190, 240)), 23: ((210, 225), (210, 240)), 56: ((230, 225), (230, 240)),
    16: ((160, 252), (175, 254)), 20: ((160, 300), (175, 298)),
    35: ((260, 252), (245, 254)), 12: ((260, 275), (245, 276)), 45: ((260, 298), (245, 298)),
    31: ((190, 325), (190, 310)), 8: ((210, 325), (210, 310)), 33: ((230, 325), (230, 310)),
    # g
    1: ((210, 355), (210, 373)), 7: ((190, 375), (199, 388)), 13: ((230, 375), (221, 388)),
    10: ((155, 410), (172, 410)), 25: ((255, 420), (240, 410)),
    15: ((190, 445), (199, 432)), 2: ((210, 465), (210, 447)), 46: ((230, 445), (221, 432)),
    # heart
    51: ((262, 450), (279, 450.3)), 21: ((322, 414), (313.1, 429.7)),
    40: ((320, 488), (312.4, 472.8)), 26: ((291, 469), (301.3, 450.7)),
    # spleen + solar plexus
    **_SPLEEN,
    **{g: (_mirror(_SPLEEN[s][0]), _mirror(_SPLEEN[s][1])) for g, s in _SP_MIRROR.items()},
    # sacral
    5: ((190, 505), (190, 520)), 14: ((210, 505), (210, 520)), 29: ((230, 505), (230, 520)),
    34: ((160, 535), (175, 537)), 27: ((160, 570), (175, 570)), 59: ((260, 570), (245, 570)),
    42: ((190, 605), (190, 590)), 3: ((210, 605), (210, 590)), 9: ((230, 605), (230, 590)),
    # root
    53: ((190, 640), (190, 655)), 60: ((210, 640), (210, 655)), 52: ((230, 640), (230, 655)),
    54: ((160, 668), (175, 670)), 38: ((160, 693), (175, 693)), 58: ((160, 718), (175, 716)),
    19: ((260, 668), (245, 670)), 39: ((260, 693), (245, 693)), 41: ((260, 718), (245, 716)),
}  # fmt: skip

# Waypoints for channels that would otherwise cut through a centre or another
# channel's gate, listed from the channel key's first gate to its second.
ROUTES: dict[str, tuple[Point, ...]] = {
    "12-22": ((336, 398),),
    "35-36": ((352, 392),),
    "10-20": ((142, 350),),
    "20-34": ((134, 348), (134, 482)),
    "10-34": ((145, 480),),
    "26-44": ((232, 484), (150, 491)),
}


@dataclass(frozen=True, slots=True)
class Half:
    channel: str
    gate: int
    points: tuple[Point, ...]  # from the gate's anchor to the channel midpoint

    @property
    def key(self) -> str:
        return f"{self.channel}@{self.gate}"

    @property
    def d(self) -> str:
        head, *rest = self.points
        return f"M{_fmt(head)}" + "".join(f"L{_fmt(p)}" for p in rest)


def _fmt(p: Point) -> str:
    return f"{p[0]:g} {p[1]:g}"


def _length(points: tuple[Point, ...]) -> float:
    return sum(math.dist(a, b) for a, b in itertools.pairwise(points))


def _split(points: tuple[Point, ...]) -> tuple[tuple[Point, ...], tuple[Point, ...]]:
    """Split a polyline at half its length → (start…mid, end…mid)."""
    target = _length(points) / 2
    walked = 0.0
    for i, (a, b) in enumerate(itertools.pairwise(points)):
        seg = math.dist(a, b)
        if walked + seg >= target:
            mid = _lerp(a, b, (target - walked) / seg)
            first = (*points[: i + 1], mid)
            second = (*reversed(points[i + 1 :]), mid)
            return first, second
        walked += seg
    raise AssertionError("unreachable")


def channel_polyline(key: str, gates: tuple[int, int]) -> tuple[Point, ...]:
    a, b = gates
    return (GATE_POSITIONS[a][0], *ROUTES.get(key, ()), GATE_POSITIONS[b][0])


@cache
def halves() -> tuple[Half, ...]:
    out = []
    for ch in channel_index():
        first, second = _split(channel_polyline(ch.key, ch.gates))
        out.append(Half(ch.key, ch.gates[0], first))
        out.append(Half(ch.key, ch.gates[1], second))
    return tuple(out)


def rounded_polygon_path(points: tuple[Point, ...], radius: float) -> str:
    """SVG path for a polygon with rounded corners (radius 0 → sharp)."""
    if radius <= 0:
        return "M" + "L".join(_fmt(p) for p in points) + "Z"
    n = len(points)
    parts = []
    for i in range(n):
        prev, cur, nxt = points[i - 1], points[i], points[(i + 1) % n]
        r = min(radius, math.dist(prev, cur) / 2, math.dist(cur, nxt) / 2)
        start = _lerp(cur, prev, r / math.dist(cur, prev))
        end = _lerp(cur, nxt, r / math.dist(cur, nxt))
        parts.append(("M" if i == 0 else "L") + _fmt(start) + f"Q{_fmt(cur)} {_fmt(end)}")
    return "".join(parts) + "Z"


def center_path(center: str) -> str:
    return rounded_polygon_path(CENTER_SHAPES[center], CENTER_CORNER.get(center, 3))


def center_label_position(center: str) -> Point:
    pts = CENTER_SHAPES[center]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
