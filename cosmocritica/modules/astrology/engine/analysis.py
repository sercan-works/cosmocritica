"""Chart-wide features: element/modality balance, hemispheres, stelliums, chart ruler.

All of them count the ten planets (Sun–Pluto) only, not the nodes, Chiron or Lilith.
"""

from __future__ import annotations

from .data import signs as S
from .zodiac import rulers_of

#: Planets sharing a sign or a house that make a stellium.
STELLIUM_MIN = 3

ABOVE = frozenset(range(7, 13))  # houses 7–12: above the horizon
EAST = frozenset({10, 11, 12, 1, 2, 3})  # the Ascendant's side of the meridian


def _planets(bodies: dict[str, dict]) -> list[tuple[str, dict]]:
    return [(str(p), bodies[str(p)]) for p in S.PLANETS]


def balance(bodies: dict[str, dict]) -> dict:
    elements: dict[str, list[str]] = {e: [] for e in S.ELEMENTS}
    modalities: dict[str, list[str]] = {m: [] for m in S.MODALITIES}
    for key, body in _planets(bodies):
        elements[S.ELEMENT[body["sign"]]].append(key)
        modalities[S.MODALITY[body["sign"]]].append(key)
    return {"elements": elements, "modalities": modalities, "hemispheres": hemispheres(bodies)}


def hemispheres(bodies: dict[str, dict]) -> dict | None:
    planets = _planets(bodies)
    if any(body["house"] is None for _, body in planets):
        return None
    return {
        "above": [k for k, b in planets if b["house"] in ABOVE],
        "below": [k for k, b in planets if b["house"] not in ABOVE],
        "east": [k for k, b in planets if b["house"] in EAST],
        "west": [k for k, b in planets if b["house"] not in EAST],
    }


def stelliums(bodies: dict[str, dict]) -> list[dict]:
    planets = _planets(bodies)
    found = []
    for sign in S.SIGNS:
        members = [k for k, b in planets if b["sign"] == sign]
        if len(members) >= STELLIUM_MIN:
            found.append({"by": "sign", "key": sign, "bodies": members})
    for house in range(1, 13):
        members = [k for k, b in planets if b["house"] == house]
        if len(members) >= STELLIUM_MIN:
            found.append({"by": "house", "key": house, "bodies": members})
    return found


def chart_ruler(angles: dict | None) -> dict | None:
    """Ruler of the Ascendant's sign, modern and traditional (None without a birth time)."""
    return rulers_of(angles["asc"]["sign"]) if angles else None


def analyze(bodies: dict[str, dict], angles: dict | None) -> dict:
    return {
        "balance": balance(bodies),
        "stelliums": stelliums(bodies),
        "chart_ruler": chart_ruler(angles),
    }
