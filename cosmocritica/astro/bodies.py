"""Celestial bodies used by the platform."""

from enum import StrEnum


class Body(StrEnum):
    SUN = "sun"
    EARTH = "earth"
    MOON = "moon"
    NORTH_NODE = "north_node"
    SOUTH_NODE = "south_node"
    MERCURY = "mercury"
    VENUS = "venus"
    MARS = "mars"
    JUPITER = "jupiter"
    SATURN = "saturn"
    URANUS = "uranus"
    NEPTUNE = "neptune"
    PLUTO = "pluto"
    CHIRON = "chiron"
    #: Black Moon Lilith: the *mean* lunar apogee, projected onto the ecliptic.
    LILITH = "lilith"


#: Human Design's 13 activations, in the conventional display order.
HD_BODIES: tuple[Body, ...] = (
    Body.SUN,
    Body.EARTH,
    Body.NORTH_NODE,
    Body.SOUTH_NODE,
    Body.MOON,
    Body.MERCURY,
    Body.VENUS,
    Body.MARS,
    Body.JUPITER,
    Body.SATURN,
    Body.URANUS,
    Body.NEPTUNE,
    Body.PLUTO,
)

#: Western astrology chart points, in the conventional display order.
WESTERN_BODIES: tuple[Body, ...] = (
    Body.SUN,
    Body.MOON,
    Body.MERCURY,
    Body.VENUS,
    Body.MARS,
    Body.JUPITER,
    Body.SATURN,
    Body.URANUS,
    Body.NEPTUNE,
    Body.PLUTO,
    Body.NORTH_NODE,
    Body.SOUTH_NODE,
    Body.CHIRON,
    Body.LILITH,
)

#: Bodies that are *derived* (opposite points) rather than looked up in an ephemeris.
DERIVED_OPPOSITES: dict[Body, Body] = {Body.EARTH: Body.SUN, Body.SOUTH_NODE: Body.NORTH_NODE}
