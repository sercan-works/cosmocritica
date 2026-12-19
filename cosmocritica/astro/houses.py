"""Chart angles (Ascendant, Midheaven) and house cusps.

Everything is a tropical ecliptic longitude of date (degrees), the same frame as the
provider's planets. The geometry needs three numbers: the right ascension of the
Midheaven (RAMC, the local apparent sidereal time), the true obliquity and the
geographic latitude.

Placidus divides each point's diurnal and nocturnal semi-arcs into thirds, so it is
undefined where parts of the ecliptic never rise or set (beyond the polar circles,
|latitude| ≥ 90° − ε ≈ 66.56°). There it falls back to Porphyry, as Swiss Ephemeris does,
and :attr:`Houses.system` says which system was actually used.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from .provider import EphemerisProvider, normalize, wrap180


class HouseSystem(StrEnum):
    PLACIDUS = "placidus"
    PORPHYRY = "porphyry"
    EQUAL = "equal"
    WHOLE_SIGN = "whole_sign"


DEFAULT_SYSTEM = HouseSystem.PLACIDUS

#: Placidus iteration: convergence threshold (degrees) and iteration cap.
_TOLERANCE = 1e-10
_MAX_ITERATIONS = 100


class PolarLatitudeError(ValueError):
    """The requested house system is undefined at this latitude."""


def house_of(cusps: Sequence[float], longitude: float) -> int:
    """House number (1–12) that contains an ecliptic longitude, given the twelve cusps."""
    for i, start in enumerate(cusps):
        width = (cusps[(i + 1) % 12] - start) % 360.0
        if (longitude - start) % 360.0 < width:
            return i + 1
    raise AssertionError("house cusps do not cover the circle")  # pragma: no cover


@dataclass(frozen=True)
class Houses:
    requested: HouseSystem
    system: HouseSystem
    #: Twelve cusps; ``cusps[0]`` starts the 1st house.
    cusps: tuple[float, ...]
    asc: float
    mc: float
    ramc: float

    @property
    def fell_back(self) -> bool:
        return self.system != self.requested

    def house_of(self, longitude: float) -> int:
        """House number (1–12) that contains an ecliptic longitude."""
        return house_of(self.cusps, longitude)

    def to_dict(self) -> dict:
        return {
            "requested": str(self.requested),
            "system": str(self.system),
            "cusps": list(self.cusps),
            "asc": self.asc,
            "mc": self.mc,
            "ramc": self.ramc,
        }


def _deg_atan2(y: float, x: float) -> float:
    return float(normalize(np.degrees(np.arctan2(y, x))))


def angles(ramc: float, obliquity: float, latitude: float) -> tuple[float, float]:
    """(Ascendant, Midheaven) for a RAMC, true obliquity and geographic latitude (degrees).

    Inside the polar circles the horizon formula can return the ecliptic point setting
    in the west. As Swiss Ephemeris does, the opposite point is used then, so the
    Ascendant always lies within 180° after the MC and the houses keep their order.
    Elsewhere this never triggers.
    """
    r, e, phi = np.radians([ramc, obliquity, latitude])
    mc = _deg_atan2(np.sin(r), np.cos(r) * np.cos(e))
    asc = _deg_atan2(np.cos(r), -(np.sin(r) * np.cos(e) + np.tan(phi) * np.sin(e)))
    if (asc - mc) % 360.0 >= 180.0:
        asc = float(normalize(asc + 180.0))
    return asc, mc


def _longitude_of_ra(ra: float, obliquity_rad: float) -> float:
    """Ecliptic longitude of the ecliptic point with right ascension ``ra`` (degrees)."""
    ra_rad = np.radians(ra)
    return _deg_atan2(np.sin(ra_rad), np.cos(ra_rad) * np.cos(obliquity_rad))


def _placidus_cusp(ramc: float, obliquity: float, latitude: float, fraction: float, above: bool) -> float:
    """Ecliptic point that has covered ``fraction`` of its semi-arc from the meridian.

    Above the horizon (houses 11, 12) the point sits ``fraction`` of its diurnal
    semi-arc east of the upper meridian; below it (houses 2, 3) ``fraction`` of its
    nocturnal semi-arc east of the lower meridian. Solved by fixed-point iteration
    on the point's right ascension.
    """
    e = np.radians(obliquity)
    tan_phi = np.tan(np.radians(latitude))
    ra = ramc + (fraction * 90.0 if above else 180.0 - fraction * 90.0)
    for _ in range(_MAX_ITERATIONS):
        declination = np.arcsin(np.sin(e) * np.sin(np.radians(_longitude_of_ra(ra, e))))
        product = tan_phi * np.tan(declination)
        if abs(product) >= 1.0:
            raise PolarLatitudeError("Placidus is undefined at this latitude.")
        ascensional_difference = np.degrees(np.arcsin(product))
        if above:
            new_ra = ramc + fraction * (90.0 + ascensional_difference)
        else:
            new_ra = ramc + 180.0 - fraction * (90.0 - ascensional_difference)
        if abs(wrap180(new_ra - ra)) < _TOLERANCE:
            return _longitude_of_ra(new_ra, e)
        ra = new_ra
    raise PolarLatitudeError("Placidus iteration did not converge.")


def _with_opposites(asc: float, c2: float, c3: float, mc: float, c11: float, c12: float) -> tuple[float, ...]:
    first_half = (asc, c2, c3, normalize(mc + 180.0), normalize(c11 + 180.0), normalize(c12 + 180.0))
    second_half = tuple(float(normalize(c + 180.0)) for c in first_half)
    return tuple(float(c) for c in first_half) + second_half


def placidus_cusps(ramc: float, obliquity: float, latitude: float) -> tuple[float, ...]:
    if abs(latitude) >= 90.0 - obliquity:
        raise PolarLatitudeError("Placidus is undefined beyond the polar circles.")
    asc, mc = angles(ramc, obliquity, latitude)
    c11 = _placidus_cusp(ramc, obliquity, latitude, 1 / 3, above=True)
    c12 = _placidus_cusp(ramc, obliquity, latitude, 2 / 3, above=True)
    c2 = _placidus_cusp(ramc, obliquity, latitude, 2 / 3, above=False)
    c3 = _placidus_cusp(ramc, obliquity, latitude, 1 / 3, above=False)
    return _with_opposites(asc, c2, c3, mc, c11, c12)


def porphyry_cusps(asc: float, mc: float) -> tuple[float, ...]:
    """Each quadrant between the angles trisected in ecliptic longitude."""
    upper = (asc - mc) % 360.0  # MC → Ascendant
    lower = 180.0 - upper  # Ascendant → IC
    c11, c12 = normalize(mc + upper / 3), normalize(mc + 2 * upper / 3)
    c2, c3 = normalize(asc + lower / 3), normalize(asc + 2 * lower / 3)
    return _with_opposites(asc, c2, c3, mc, c11, c12)


def equal_cusps(asc: float) -> tuple[float, ...]:
    return tuple(float(normalize(asc + 30.0 * i)) for i in range(12))


def whole_sign_cusps(asc: float) -> tuple[float, ...]:
    first = asc - asc % 30.0
    return tuple(float(normalize(first + 30.0 * i)) for i in range(12))


def houses_from_ramc(
    ramc: float, obliquity: float, latitude: float, system: HouseSystem = DEFAULT_SYSTEM
) -> Houses:
    asc, mc = angles(ramc, obliquity, latitude)
    used = system
    if system == HouseSystem.PLACIDUS:
        try:
            cusps = placidus_cusps(ramc, obliquity, latitude)
        except PolarLatitudeError:
            used = HouseSystem.PORPHYRY
            cusps = porphyry_cusps(asc, mc)
    elif system == HouseSystem.PORPHYRY:
        cusps = porphyry_cusps(asc, mc)
    elif system == HouseSystem.EQUAL:
        cusps = equal_cusps(asc)
    elif system == HouseSystem.WHOLE_SIGN:
        cusps = whole_sign_cusps(asc)
    else:  # pragma: no cover
        raise ValueError(f"Unknown house system: {system}")
    return Houses(requested=system, system=used, cusps=cusps, asc=asc, mc=mc, ramc=float(ramc))


def compute_houses(
    provider: EphemerisProvider,
    jd_tt: float,
    latitude: float,
    longitude: float,
    system: HouseSystem = DEFAULT_SYSTEM,
) -> Houses:
    """Houses for a TT instant at a place (geographic latitude, east longitude, degrees)."""
    if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
        raise ValueError("Latitude must be within ±90° and longitude within ±180°.")
    ramc = float(normalize(provider.sidereal_time(jd_tt) + longitude))
    return houses_from_ramc(ramc, provider.true_obliquity(jd_tt), latitude, system)
