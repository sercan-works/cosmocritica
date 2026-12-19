"""Keys of the reading texts (``AstroText.key``) and which combinations exist.

``sign:aries``, ``body:sun``, ``house:5``, ``element:fire``, ``modality:fixed``,
``in_sign:sun:aries`` (a body in a sign), ``in_house:sun:5`` (a body in a house),
``aspect:trine`` (an aspect type) and ``pair:sun:moon:soft`` (two points in aspect,
read by tone: blend for the conjunction, soft for trine and sextile, hard for square
and opposition).

Money and abundance: ``money:sign:taurus`` (the sign on the 2nd house cusp: how you
earn), ``money:ruler:10`` (the house the 2nd house's ruler sits in: where the money
comes from), ``money:jupiter:5`` (Jupiter's house: where abundance opens) and
``money:planet:saturn`` (a planet in the 2nd house).

Synastry (two people): ``syn_pair:moon:venus:soft`` (one person's point in aspect to the
other's, the points in ``compatibility.READ_POINTS`` order, so the key holds whichever
person's Moon), ``syn_house:venus:7`` (one person's planet in the other's house),
``syn_area:moods:high`` (a life area's score band) and ``syn_all:mid`` (the overall harmony
band). Pair and house texts name the two people through placeholders: in a pair ``{a}`` is
the owner of the key's first point and ``{b}`` of the second; in a house text ``{a}`` owns
the planet and ``{b}`` the house (``{a:nin}`` and the other case endings of
``cosmocritica.core.turkish``).
"""

from __future__ import annotations

from itertools import combinations

from .engine import compatibility as C
from .engine.data.signs import ELEMENTS, MODALITIES, PLANETS, SIGNS

HOUSES: tuple[int, ...] = tuple(range(1, 13))
PLANET_KEYS: tuple[str, ...] = tuple(str(p) for p in PLANETS)
#: Points read beside the planets. The South Node is read through the North Node's axis.
POINT_KEYS: tuple[str, ...] = ("north_node", "chiron", "lilith")
#: Bodies and points with a text of their own (``body:<key>``).
BODY_KEYS: tuple[str, ...] = (*PLANET_KEYS, "north_node", "south_node", "chiron", "lilith", "asc", "mc")
#: Read in each sign: the planets, the points and the two angles.
IN_SIGN_KEYS: tuple[str, ...] = (*PLANET_KEYS, *POINT_KEYS, "asc", "mc")
#: Read in each house: the planets and the points (the angles define the houses).
IN_HOUSE_KEYS: tuple[str, ...] = (*PLANET_KEYS, *POINT_KEYS)

MAJOR_ASPECT_KEYS: tuple[str, ...] = ("conjunction", "opposition", "trine", "square", "sextile")
TONE_KEYS: tuple[str, ...] = ("blend", "soft", "hard")
ANGLE_KEYS: tuple[str, ...] = ("asc", "mc")
#: These pairs stay in aspect for years and everyone born then shares them: the reading skips them.
GENERATIONAL_PAIRS = frozenset({("uranus", "neptune"), ("uranus", "pluto"), ("neptune", "pluto")})
#: Seen from the Earth, Mercury stays within 28° of the Sun and Venus within 47° (and the two
#: within about 76° of each other), so these pairs only ever meet in some tones.
POSSIBLE_TONES: dict[tuple[str, str], tuple[str, ...]] = {
    ("sun", "mercury"): ("blend",),
    ("sun", "venus"): ("blend",),
    ("mercury", "venus"): ("blend", "soft"),
}
#: Order inside a pair key: the planets as listed, then the angles.
PAIR_ORDER: tuple[str, ...] = (*PLANET_KEYS, *ANGLE_KEYS)
#: Texts that also list steps to lean into (``toward``) and habits to loosen (``release``).
LIST_PREFIXES: tuple[str, ...] = ("in_sign:north_node:", "in_house:north_node:", "money:sign:")
#: Synastry area texts by score band; ``quiet`` when the two charts barely touch there.
AREA_BANDS: tuple[str, ...] = ("high", "mid", "low", "quiet")
HARMONY_BANDS: tuple[str, ...] = ("high", "mid", "low")
#: Texts that name the two people (``{a}``, ``{b:e}``…).
NAMED_PREFIXES: tuple[str, ...] = ("syn_pair:", "syn_house:")


def sign_key(sign: str) -> str:
    return f"sign:{sign}"


def body_key(body: str) -> str:
    return f"body:{body}"


def house_key(house: int) -> str:
    return f"house:{house}"


def element_key(element: str) -> str:
    return f"element:{element}"


def modality_key(modality: str) -> str:
    return f"modality:{modality}"


def in_sign_key(body: str, sign: str) -> str:
    return f"in_sign:{body}:{sign}"


def in_house_key(body: str, house: int) -> str:
    return f"in_house:{body}:{house}"


def aspect_key(aspect: str) -> str:
    return f"aspect:{aspect}"


def pair_key(a: str, b: str, tone: str) -> str:
    return f"pair:{a}:{b}:{tone}"


def ordered(a: str, b: str) -> tuple[str, str] | None:
    """The pair in key order, or None when either side has no pair texts (nodes, Chiron…)."""
    if a not in PAIR_ORDER or b not in PAIR_ORDER:
        return None
    return (a, b) if PAIR_ORDER.index(a) < PAIR_ORDER.index(b) else (b, a)


def pair_tones(a: str, b: str) -> tuple[str, ...]:
    """Tones read for an ordered pair: planets with each other, planets on an angle (conjunction)."""
    if b in ANGLE_KEYS:
        return ("blend",) if a in PLANET_KEYS else ()
    if (a, b) in GENERATIONAL_PAIRS:
        return ()
    return POSSIBLE_TONES.get((a, b), TONE_KEYS)


def pairs() -> list[tuple[str, str]]:
    """Every pair with texts: planet with planet, then planet with Ascendant and MC."""
    planet_pairs = [p for p in combinations(PLANET_KEYS, 2) if pair_tones(*p)]
    return planet_pairs + [(p, angle) for angle in ANGLE_KEYS for p in PLANET_KEYS]


def money_sign_key(sign: str) -> str:
    return f"money:sign:{sign}"


def money_ruler_key(house: int) -> str:
    return f"money:ruler:{house}"


def money_jupiter_key(house: int) -> str:
    return f"money:jupiter:{house}"


def money_planet_key(body: str) -> str:
    return f"money:planet:{body}"


def syn_pair_key(a: str, b: str, tone: str) -> str:
    return f"syn_pair:{a}:{b}:{tone}"


def syn_house_key(body: str, house: int) -> str:
    return f"syn_house:{body}:{house}"


def syn_area_key(area: str, band: str) -> str:
    return f"syn_area:{area}:{band}"


def syn_all_key(band: str) -> str:
    return f"syn_all:{band}"


def syn_pairs() -> list[tuple[str, str]]:
    """Every pair of the two people's points with texts, a point with itself included
    (her Sun and his Sun); pairs the age gap alone explains are left out."""
    points = C.READ_POINTS
    return [(a, b) for i, a in enumerate(points) for b in points[i:] if (a, b) not in C.AGE_PAIRS]


def has_names(key: str) -> bool:
    return key.startswith(NAMED_PREFIXES)


def has_lists(key: str) -> bool:
    return key.startswith(LIST_PREFIXES)


def all_keys() -> list[str]:
    """Every key, in the order the admin lists them."""
    keys = [sign_key(s) for s in SIGNS]
    keys += [body_key(b) for b in BODY_KEYS]
    keys += [house_key(h) for h in HOUSES]
    keys += [element_key(e) for e in ELEMENTS]
    keys += [modality_key(m) for m in MODALITIES]
    keys += [in_sign_key(b, s) for b in IN_SIGN_KEYS for s in SIGNS]
    keys += [in_house_key(b, h) for b in IN_HOUSE_KEYS for h in HOUSES]
    keys += [aspect_key(a) for a in MAJOR_ASPECT_KEYS]
    keys += [pair_key(a, b, t) for a, b in pairs() for t in pair_tones(a, b)]
    keys += [money_sign_key(s) for s in SIGNS]
    keys += [money_ruler_key(h) for h in HOUSES]
    keys += [money_jupiter_key(h) for h in HOUSES]
    keys += [money_planet_key(p) for p in PLANET_KEYS]
    keys += [syn_pair_key(a, b, t) for a, b in syn_pairs() for t in TONE_KEYS]
    keys += [syn_house_key(p, h) for p in PLANET_KEYS for h in HOUSES]
    keys += [syn_area_key(area, band) for area in C.AREA_KEYS for band in AREA_BANDS]
    keys += [syn_all_key(band) for band in HARMONY_BANDS]
    return keys
