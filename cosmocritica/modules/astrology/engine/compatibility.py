"""Relationship scores from a synastry: six life areas, harmony against tension.

Pure and deterministic. The scores are worked out from the stored synastry aspects
each time the page is shown, so tuning these numbers needs no recompute.

* Each aspect between the two people's planets or Ascendants (``READ_POINTS``) weighs
  ``ASPECT_WEIGHT × POINT_WEIGHT(a) × POINT_WEIGHT(b) × tightness``. Tightness falls
  from 1 at exact to ``EDGE_TIGHTNESS`` at the edge of the orb.
* The tone splits that weight into harmony and tension: trines and sextiles are
  harmony, squares tension, oppositions mostly tension (with some pull of opposites).
  A conjunction is as easy as the harder of its two planets (``CONJUNCTION_EASE``),
  and Venus or Jupiter soften a hard aspect (``HARD_EASE``).
* An area (``AREAS``) collects the aspects that touch its planets, so one aspect can
  count in two areas (the Moon square Venus: moods and love). The overall split
  counts each aspect once.
* A score is the harmony share with a pseudo-count (``PRIOR``) that pulls thin
  evidence towards 50: one loose trine is not "100 % harmony".

The bands (``AREA_BANDS``, ``INTENSITY_BANDS``) were set from ten thousand random
pairs of birth moments, so "strong" means stronger than most couples.
"""

from __future__ import annotations

from .data.aspects import ORB_FACTOR, SYNASTRY_ASPECTS

#: Life areas, in reading order, and the points whose contacts each one collects.
AREAS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("moods", ("moon",)),
    ("love", ("venus", "mars")),
    ("identity", ("sun", "asc")),
    ("mind", ("mercury",)),
    ("luck", ("jupiter",)),
    ("duty", ("saturn",)),
)
AREA_KEYS: tuple[str, ...] = tuple(key for key, _points in AREAS)
AREA_OF: dict[str, str] = {point: key for key, points in AREAS for point in points}
#: Points whose contacts are scored and read. The outer planets count in the area of the
#: personal point they touch; the nodes, Chiron, Lilith and the MC stay on the technical view.
READ_POINTS: tuple[str, ...] = (
    "sun",
    "moon",
    "mercury",
    "venus",
    "mars",
    "jupiter",
    "saturn",
    "uranus",
    "neptune",
    "pluto",
    "asc",
)
PERSONAL: frozenset[str] = frozenset({"sun", "moon", "mercury", "venus", "mars"})
#: Pairs that follow from the age gap alone (same age: Saturn on Saturn, and so on);
#: everyone born that year shares them, so they are neither read nor scored.
AGE_PAIRS: frozenset[tuple[str, str]] = frozenset(
    (a, b)
    for i, a in enumerate(("jupiter", "saturn", "uranus", "neptune", "pluto"))
    for b in ("jupiter", "saturn", "uranus", "neptune", "pluto")[i:]
    if (a, b) != ("jupiter", "saturn")
)

ASPECT_WEIGHT: dict[str, float] = {
    "conjunction": 1.0,
    "opposition": 0.85,
    "square": 0.85,
    "trine": 0.8,
    "sextile": 0.6,
}
POINT_WEIGHT: dict[str, float] = {
    "sun": 1.2,
    "moon": 1.2,
    "venus": 1.1,
    "mars": 1.1,
    "asc": 1.0,
    "mercury": 0.9,
    "saturn": 0.9,
    "jupiter": 0.8,
    "pluto": 0.7,
    "uranus": 0.6,
    "neptune": 0.6,
}
EDGE_TIGHTNESS = 0.25
#: Harmony share of each aspect type before the planets are considered.
BASE_EASE: dict[str, float] = {"trine": 1.0, "sextile": 1.0, "square": 0.0, "opposition": 0.25}
#: Harmony share of a conjunction with this point: the harder of the two planets wins.
CONJUNCTION_EASE: dict[str, float] = {
    "venus": 1.0,
    "jupiter": 1.0,
    "sun": 0.85,
    "moon": 0.85,
    "mercury": 0.85,
    "asc": 0.85,
    "mars": 0.6,
    "neptune": 0.6,
    "uranus": 0.5,
    "saturn": 0.4,
    "pluto": 0.35,
}
#: The benefics take some of the edge off a square or an opposition.
HARD_EASE: dict[str, float] = {"venus": 0.2, "jupiter": 0.25}
#: Pseudo-weight added to both harmony and tension before taking the share.
PRIOR = 0.6
#: Area score bands; an area with less weight than ``QUIET_WEIGHT`` reads as quiet.
HIGH_SCORE, LOW_SCORE = 62, 46
QUIET_WEIGHT = 0.45
#: Total weight of all scored contacts → how much the two charts touch.
INTENSITY_BANDS: tuple[tuple[float, str], ...] = ((9.0, "light"), (11.5, "moderate"), (14.0, "strong"))
INTENSE = "intense"
#: Overall harmony share bands.
HIGH_HARMONY, LOW_HARMONY = 62, 50

_ORBS = {a.key: a.orb for a in SYNASTRY_ASPECTS}
_ORDER = {key: i for i, key in enumerate(READ_POINTS)}


def ordered(a: str, b: str) -> tuple[str, str]:
    return (a, b) if _ORDER[a] <= _ORDER[b] else (b, a)


def readable(aspect: dict) -> bool:
    """A major aspect between two read points that the age gap alone does not explain."""
    a, b = aspect["a"], aspect["b"]
    if not aspect.get("major", True) or a not in _ORDER or b not in _ORDER:
        return False
    return ordered(a, b) not in AGE_PAIRS and aspect["aspect"] in ASPECT_WEIGHT


def tightness(aspect: dict) -> float:
    limit = _ORBS[aspect["aspect"]] * max(ORB_FACTOR.get(aspect["a"], 1.0), ORB_FACTOR.get(aspect["b"], 1.0))
    closeness = max(0.0, 1.0 - aspect["orb"] / limit)
    return EDGE_TIGHTNESS + (1.0 - EDGE_TIGHTNESS) * closeness


def ease(aspect: dict) -> float:
    """Share of the aspect's weight that reads as harmony (0 → all tension, 1 → all harmony)."""
    a, b, kind = aspect["a"], aspect["b"], aspect["aspect"]
    if kind == "conjunction":
        return min(CONJUNCTION_EASE[a], CONJUNCTION_EASE[b])
    base = BASE_EASE[kind]
    if base < 1.0:
        base += max(HARD_EASE.get(a, 0.0), HARD_EASE.get(b, 0.0))
    return min(base, 1.0)


def areas_of(a: str, b: str) -> list[str]:
    """The areas an aspect counts in: its points' areas, in reading order, once each."""
    found = {AREA_OF[p] for p in (a, b) if p in AREA_OF}
    return [key for key in AREA_KEYS if key in found]


def contact(aspect: dict) -> dict:
    weight = ASPECT_WEIGHT[aspect["aspect"]] * POINT_WEIGHT[aspect["a"]] * POINT_WEIGHT[aspect["b"]]
    weight *= tightness(aspect)
    share = ease(aspect)
    return {
        "aspect": aspect,
        "weight": weight,
        "harmony": weight * share,
        "tension": weight * (1.0 - share),
        "areas": areas_of(aspect["a"], aspect["b"]),
    }


def share(harmony: float, tension: float) -> int:
    """Harmony as a percentage, pulled towards 50 by the prior."""
    return round(100 * (harmony + PRIOR) / (harmony + tension + 2 * PRIOR))


def area_band(score: int, weight: float) -> str:
    if weight < QUIET_WEIGHT:
        return "quiet"
    if score >= HIGH_SCORE:
        return "high"
    return "low" if score < LOW_SCORE else "mid"


def intensity(weight: float) -> str:
    for limit, band in INTENSITY_BANDS:
        if weight < limit:
            return band
    return INTENSE


def harmony_band(harmony_pct: int) -> str:
    if harmony_pct >= HIGH_HARMONY:
        return "high"
    return "low" if harmony_pct < LOW_HARMONY else "mid"


def score(aspects: list[dict]) -> dict:
    """Scores for one synastry's aspects (``a`` is person A's point, ``b`` person B's).

    ``contacts`` lists the scored aspects, heaviest first; each area holds the indexes
    of its contacts in that list.
    """
    contacts = sorted((contact(x) for x in aspects if readable(x)), key=lambda c: -c["weight"])
    areas = []
    for key in AREA_KEYS:
        members = [i for i, c in enumerate(contacts) if key in c["areas"]]
        harmony = sum(contacts[i]["harmony"] for i in members)
        tension = sum(contacts[i]["tension"] for i in members)
        area_score = share(harmony, tension)
        areas.append(
            {
                "key": key,
                "score": area_score,
                "band": area_band(area_score, harmony + tension),
                "harmony": harmony,
                "tension": tension,
                "contacts": members,
            }
        )
    harmony = sum(c["harmony"] for c in contacts)
    tension = sum(c["tension"] for c in contacts)
    harmony_pct = share(harmony, tension)
    return {
        "harmony_pct": harmony_pct,
        "tension_pct": 100 - harmony_pct,
        "harmony_band": harmony_band(harmony_pct),
        "weight": harmony + tension,
        "intensity": intensity(harmony + tension),
        "areas": areas,
        "contacts": contacts,
    }
