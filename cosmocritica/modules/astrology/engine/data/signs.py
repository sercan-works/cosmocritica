"""The twelve signs and the planets' essential dignities (language-neutral keys)."""

from cosmocritica.astro.bodies import Body

SIGNS: tuple[str, ...] = (
    "aries",
    "taurus",
    "gemini",
    "cancer",
    "leo",
    "virgo",
    "libra",
    "scorpio",
    "sagittarius",
    "capricorn",
    "aquarius",
    "pisces",
)

FIRE, EARTH, AIR, WATER = "fire", "earth", "air", "water"
ELEMENTS: tuple[str, ...] = (FIRE, EARTH, AIR, WATER)
CARDINAL, FIXED, MUTABLE = "cardinal", "fixed", "mutable"
MODALITIES: tuple[str, ...] = (CARDINAL, FIXED, MUTABLE)

ELEMENT: dict[str, str] = {sign: ELEMENTS[i % 4] for i, sign in enumerate(SIGNS)}
MODALITY: dict[str, str] = {sign: MODALITIES[i % 3] for i, sign in enumerate(SIGNS)}

#: The ten planets (Sun–Pluto): the bodies counted for balance and stelliums.
PLANETS: tuple[Body, ...] = (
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
)
CLASSICAL: tuple[Body, ...] = PLANETS[:7]

#: Sign rulers before the outer planets were discovered.
TRADITIONAL_RULER: dict[str, Body] = {
    "aries": Body.MARS,
    "taurus": Body.VENUS,
    "gemini": Body.MERCURY,
    "cancer": Body.MOON,
    "leo": Body.SUN,
    "virgo": Body.MERCURY,
    "libra": Body.VENUS,
    "scorpio": Body.MARS,
    "sagittarius": Body.JUPITER,
    "capricorn": Body.SATURN,
    "aquarius": Body.SATURN,
    "pisces": Body.JUPITER,
}
#: Modern rulers: Pluto, Uranus and Neptune take Scorpio, Aquarius and Pisces.
MODERN_RULER: dict[str, Body] = {
    **TRADITIONAL_RULER,
    "scorpio": Body.PLUTO,
    "aquarius": Body.URANUS,
    "pisces": Body.NEPTUNE,
}

#: Classical exaltations only; those proposed for the outer planets are disputed.
EXALTATION: dict[Body, str] = {
    Body.SUN: "aries",
    Body.MOON: "taurus",
    Body.MERCURY: "virgo",
    Body.VENUS: "pisces",
    Body.MARS: "capricorn",
    Body.JUPITER: "cancer",
    Body.SATURN: "libra",
}

DOMICILE, EXALTED, DETRIMENT, FALL = "domicile", "exaltation", "detriment", "fall"
