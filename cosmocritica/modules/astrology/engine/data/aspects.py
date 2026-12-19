"""Aspect definitions and orbs.

An aspect's orb is its base orb times a factor for the *wider* of the two points:
luminaries get more room, nodes, Chiron, Lilith and the angles less.
"""

from dataclasses import dataclass

from cosmocritica.astro.bodies import Body


@dataclass(frozen=True)
class AspectDef:
    key: str
    angle: float
    orb: float
    major: bool


ASPECTS: tuple[AspectDef, ...] = (
    AspectDef("conjunction", 0.0, 8.0, True),
    AspectDef("opposition", 180.0, 8.0, True),
    AspectDef("trine", 120.0, 7.0, True),
    AspectDef("square", 90.0, 7.0, True),
    AspectDef("sextile", 60.0, 5.0, True),
    AspectDef("quincunx", 150.0, 3.0, False),
    AspectDef("semisextile", 30.0, 2.0, False),
    AspectDef("semisquare", 45.0, 2.0, False),
    AspectDef("sesquiquadrate", 135.0, 2.0, False),
    AspectDef("quintile", 72.0, 2.0, False),
    AspectDef("biquintile", 144.0, 2.0, False),
)

ASC, MC = "asc", "mc"
ANGLES: tuple[str, ...] = (ASC, MC)

LUMINARY_FACTOR = 1.25
PLANET_FACTOR = 1.0
POINT_FACTOR = 0.625

ORB_FACTOR: dict[str, float] = {
    Body.SUN: LUMINARY_FACTOR,
    Body.MOON: LUMINARY_FACTOR,
    **dict.fromkeys(
        (
            Body.MERCURY,
            Body.VENUS,
            Body.MARS,
            Body.JUPITER,
            Body.SATURN,
            Body.URANUS,
            Body.NEPTUNE,
            Body.PLUTO,
        ),
        PLANET_FACTOR,
    ),
    **dict.fromkeys((Body.NORTH_NODE, Body.SOUTH_NODE, Body.CHIRON, Body.LILITH, ASC, MC), POINT_FACTOR),
}

#: The south node mirrors the north node, so it would only repeat its aspects.
EXCLUDED_FROM_ASPECTS: frozenset[str] = frozenset({Body.SOUTH_NODE})
