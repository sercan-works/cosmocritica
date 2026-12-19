"""Keys of the reading texts (``AstroText.key``) and which combinations exist.

``sign:aries``, ``body:sun``, ``house:5``, ``element:fire``, ``modality:fixed``,
``in_sign:sun:aries`` (a body in a sign) and ``in_house:sun:5`` (a body in a house).
"""

from __future__ import annotations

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


def all_keys() -> list[str]:
    """Every key, in the order the admin lists them."""
    keys = [sign_key(s) for s in SIGNS]
    keys += [body_key(b) for b in BODY_KEYS]
    keys += [house_key(h) for h in HOUSES]
    keys += [element_key(e) for e in ELEMENTS]
    keys += [modality_key(m) for m in MODALITIES]
    keys += [in_sign_key(b, s) for b in IN_SIGN_KEYS for s in SIGNS]
    keys += [in_house_key(b, h) for b in IN_HOUSE_KEYS for h in HOUSES]
    return keys
