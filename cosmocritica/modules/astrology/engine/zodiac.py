"""Signs, positions within a sign, essential dignities and rulers."""

from __future__ import annotations

from cosmocritica.astro.bodies import Body

from .data import signs as S


def sign_index(longitude: float) -> int:
    return int(longitude // 30.0) % 12


def sign_of(longitude: float) -> str:
    return S.SIGNS[sign_index(longitude)]


def zodiac_position(longitude: float) -> dict:
    """``{"lon", "sign", "degree"}`` where ``degree`` is 0–30 within the sign."""
    longitude = float(longitude) % 360.0
    return {"lon": longitude, "sign": sign_of(longitude), "degree": longitude % 30.0}


def _domiciles(body: Body) -> set[str]:
    rulers = S.TRADITIONAL_RULER if body in S.CLASSICAL else S.MODERN_RULER
    return {sign for sign, ruler in rulers.items() if ruler == body}


def _opposite(sign: str) -> str:
    return S.SIGNS[(S.SIGNS.index(sign) + 6) % 12]


def dignities_of(body: Body | str, sign: str) -> list[str]:
    """Essential dignities of a planet in a sign; empty for points such as the nodes.

    The seven classical planets keep their traditional domiciles (Mars rules Scorpio
    too); Uranus, Neptune and Pluto have their modern ones. Mercury in Virgo is both
    domicile and exalted, so this returns a list.
    """
    body = Body(body)
    if body not in S.PLANETS:
        return []
    domiciles = _domiciles(body)
    exaltation = S.EXALTATION.get(body)
    found = []
    if sign in domiciles:
        found.append(S.DOMICILE)
    if sign == exaltation:
        found.append(S.EXALTED)
    if sign in {_opposite(d) for d in domiciles}:
        found.append(S.DETRIMENT)
    if exaltation and sign == _opposite(exaltation):
        found.append(S.FALL)
    return found


def rulers_of(sign: str) -> dict[str, str]:
    return {"modern": str(S.MODERN_RULER[sign]), "traditional": str(S.TRADITIONAL_RULER[sign])}
