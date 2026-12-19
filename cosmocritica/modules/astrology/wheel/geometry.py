"""Wheel geometry: radii, longitude → screen angle, ring sectors and glyph spreading.

The Ascendant sits at 9 o'clock and the zodiac runs counter-clockwise, the usual
Western layout. Without a birth time 0° Aries takes the Ascendant's place.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

SIZE = 600
CENTER = SIZE / 2
VIEWBOX = (0, 0, SIZE, SIZE)

R_AXIS_LABEL = 287  # ASC / MC / DSC / IC labels, outside the rings
R_OUTER = 270  # zodiac band, outer edge
R_SIGN_GLYPH = 251
R_ZODIAC = 232  # zodiac band, inner edge; degree ticks hang from here
TICK_LENGTH = {1: 4, 5: 8, 10: 12}
R_PLANET = 198  # planet glyphs
R_DEGREE = 176  # degree under each glyph
R_HOUSE_NUMBER = 145
R_INNER = 128  # aspect circle

#: Smallest angular distance between two planet glyphs (degrees).
GLYPH_GAP = 7.0
MARKER_LENGTH = TICK_LENGTH[10] + 2


@dataclass(frozen=True)
class Ring:
    """Where one chart's bodies go: a marker at the true longitude, then glyph and degree."""

    edge: float  # the marker hangs inwards from here
    marker: float  # marker length
    glyph: float
    degree: float


@dataclass(frozen=True)
class Layout:
    rings: tuple[Ring, ...]  # the chart whose houses are drawn first, then an outer one
    house_number: float
    inner: float  # aspect circle
    separator: float | None = None  # circle between two rings


SINGLE = Layout(
    rings=(Ring(R_ZODIAC, MARKER_LENGTH, R_PLANET, R_DEGREE),),
    house_number=R_HOUSE_NUMBER,
    inner=R_INNER,
)
#: Bi-wheel: natal (or person A) inside, transits (or person B) in an outer ring.
BI = Layout(
    rings=(Ring(178, 7, 158, 141), Ring(R_ZODIAC, MARKER_LENGTH, 206, 189)),
    house_number=123,
    inner=110,
    separator=178,
)


def screen_angle(longitude: float, reference: float) -> float:
    """Screen angle in degrees (counter-clockwise from 3 o'clock) for an ecliptic longitude."""
    return 180.0 + (longitude - reference)


def point(radius: float, longitude: float, reference: float) -> tuple[float, float]:
    phi = math.radians(screen_angle(longitude, reference))
    return CENTER + radius * math.cos(phi), CENTER - radius * math.sin(phi)


def fmt(value: float) -> str:
    """Compact SVG number (two decimals, no trailing zeros)."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def xy(radius: float, longitude: float, reference: float) -> str:
    x, y = point(radius, longitude, reference)
    return f"{fmt(x)} {fmt(y)}"


def sector_path(start: float, end: float, r_outer: float, r_inner: float, reference: float) -> str:
    """Ring segment between two longitudes (start < end, less than 180° apart)."""
    # Longitude grows counter-clockwise on screen, which is SVG's negative sweep direction.
    return (
        f"M{xy(r_outer, start, reference)}"
        f"A{fmt(r_outer)} {fmt(r_outer)} 0 0 0 {xy(r_outer, end, reference)}"
        f"L{xy(r_inner, end, reference)}"
        f"A{fmt(r_inner)} {fmt(r_inner)} 0 0 1 {xy(r_inner, start, reference)}Z"
    )


def spread(longitudes: Mapping[str, float], gap: float = GLYPH_GAP, passes: int = 200) -> dict[str, float]:
    """Display longitudes that keep glyphs at least ``gap`` degrees apart, in zodiac order.

    Neighbours that are too close are pushed apart symmetrically until every gap is
    wide enough, so a cluster fans out around its own centre.
    """
    keys = sorted(longitudes, key=lambda k: longitudes[k] % 360.0)
    positions = [longitudes[k] % 360.0 for k in keys]
    n = len(positions)
    if n < 2 or gap * n >= 360.0:
        return dict(zip(keys, positions, strict=True))
    for _ in range(passes):
        moved = False
        for i in range(n):
            j = (i + 1) % n
            distance = positions[j] - positions[i]
            if j == 0:
                distance += 360.0
            if distance < gap - 1e-9:
                push = (gap - distance) / 2 + 1e-6
                positions[i] -= push
                positions[j] += push
                moved = True
        if not moved:
            break
    return {k: p % 360.0 for k, p in zip(keys, positions, strict=True)}
