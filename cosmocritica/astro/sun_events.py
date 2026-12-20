"""Where the Sun stands at a place through one local day: rise, set, twilight, prayer times.

Built only on the provider (apparent solar longitude, true obliquity, Greenwich apparent
sidereal time), so it agrees with the charts to the second. Geocentric: the Sun's 9″
parallax is far below a minute of time.

Astronomical moments (geometric altitude of the Sun's centre):

* sunrise / sunset: −0.833° (34′ refraction plus the 16′ semi-diameter)
* first light / dark (civil twilight): −6°
* Diyanet's imsak / yatsı: −18° rising / −17° setting
* noon: upper transit (hour angle 0)
* asr (ikindi, asr-ı evvel): the shadow equals the object plus its noon shadow,
  ``cot a = 1 + tan|φ − δ|``

:func:`prayer_times` adds Diyanet's temkin (safety minutes) to those moments, which
reproduces its published tables to within a minute or so.

A moment the Sun never reaches that day (no −18° night near the solstice above about
48.5° latitude, polar day or night) is ``None``.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from enum import StrEnum

import numpy as np

from .provider import EphemerisProvider, wrap180

#: Sampling step; crossings are then interpolated linearly (error ≪ 1 s).
STEP_MINUTES = 1.0
SUNRISE_ALTITUDE = -0.833
CIVIL_TWILIGHT_ALTITUDE = -6.0
IMSAK_ALTITUDE = -18.0
YATSI_ALTITUDE = -17.0


class SunEvent(StrEnum):
    IMSAK = "imsak"  # −18°, rising
    FIRST_LIGHT = "first_light"  # −6°, rising
    SUNRISE = "sunrise"
    NOON = "noon"
    ASR = "asr"
    SUNSET = "sunset"
    DARK = "dark"  # −6°, setting
    YATSI = "yatsi"  # −17°, setting


class Prayer(StrEnum):
    IMSAK = "imsak"
    GUNES = "gunes"
    OGLE = "ogle"
    IKINDI = "ikindi"
    AKSAM = "aksam"
    YATSI = "yatsi"


_PRAYER_EVENT: dict[Prayer, SunEvent] = {
    Prayer.IMSAK: SunEvent.IMSAK,
    Prayer.GUNES: SunEvent.SUNRISE,
    Prayer.OGLE: SunEvent.NOON,
    Prayer.IKINDI: SunEvent.ASR,
    Prayer.AKSAM: SunEvent.SUNSET,
    Prayer.YATSI: SunEvent.YATSI,
}

#: Minutes Diyanet adds to each astronomical moment for its published times.
DIYANET_TEMKIN_MINUTES: dict[Prayer, float] = {
    Prayer.IMSAK: 0.0,
    Prayer.GUNES: -7.0,
    Prayer.OGLE: 5.0,
    Prayer.IKINDI: 4.0,
    Prayer.AKSAM: 7.0,
    Prayer.YATSI: 0.0,
}


def solar_position(
    provider: EphemerisProvider, jd_tt: float | np.ndarray, latitude: float, longitude: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Altitude, hour angle and declination of the Sun (degrees) at a place."""
    lam = np.radians(np.asarray(provider.sun_longitude(jd_tt), dtype=float))
    eps = np.radians(np.asarray(provider.true_obliquity(jd_tt), dtype=float))
    ra = np.degrees(np.arctan2(np.cos(eps) * np.sin(lam), np.cos(lam)))
    dec = np.arcsin(np.sin(eps) * np.sin(lam))
    hour = wrap180(np.asarray(provider.sidereal_time(jd_tt), dtype=float) + longitude - ra)
    phi = math.radians(latitude)
    alt = np.arcsin(math.sin(phi) * np.sin(dec) + math.cos(phi) * np.cos(dec) * np.cos(np.radians(hour)))
    return np.degrees(alt), hour, np.degrees(dec)


def _crossing(values: np.ndarray, level: float, *, rising: bool, lo: int, hi: int) -> float | None:
    """First fractional sample index in ``[lo, hi]`` where ``values`` crosses ``level``."""
    seg = values[lo : hi + 1]
    if rising:
        hits = np.flatnonzero((seg[:-1] < level) & (seg[1:] >= level))
    else:
        hits = np.flatnonzero((seg[:-1] >= level) & (seg[1:] < level))
    if not len(hits):
        return None
    i = int(hits[0])
    return lo + i + (level - seg[i]) / (seg[i + 1] - seg[i])


def asr_altitude(latitude: float, declination: float, shadow_factor: float = 1.0) -> float:
    """Altitude at which an object's shadow is ``shadow_factor`` times it plus its noon shadow."""
    noon_shadow = math.tan(math.radians(abs(latitude - declination)))
    return math.degrees(math.atan(1.0 / (shadow_factor + noon_shadow)))


def sun_events(
    provider: EphemerisProvider, day_start_utc: datetime, latitude: float, longitude: float
) -> dict[SunEvent, datetime | None]:
    """Astronomical moments of the 24 hours from ``day_start_utc`` (the place's local midnight)."""
    if day_start_utc.tzinfo is None:
        raise ValueError("day_start_utc must be timezone-aware.")
    count = int(24 * 60 / STEP_MINUTES) + 1
    jd0 = provider.to_tt(day_start_utc)
    jds = jd0 + np.arange(count) * STEP_MINUTES / 1440.0
    alt, hour, dec = solar_position(provider, jds, latitude, longitude)
    last = count - 1

    noon = _crossing(hour, 0.0, rising=True, lo=0, hi=last)
    if noon is None:  # pragma: no cover - only for a zone far from its meridian
        noon = float(np.argmax(alt))
    mid = int(noon)

    def at(index: float | None) -> datetime | None:
        if index is None:
            return None
        return day_start_utc + timedelta(minutes=float(index) * STEP_MINUTES)

    dec_noon = float(np.interp(noon, np.arange(count), dec))
    events = {
        SunEvent.IMSAK: _crossing(alt, IMSAK_ALTITUDE, rising=True, lo=0, hi=mid),
        SunEvent.FIRST_LIGHT: _crossing(alt, CIVIL_TWILIGHT_ALTITUDE, rising=True, lo=0, hi=mid),
        SunEvent.SUNRISE: _crossing(alt, SUNRISE_ALTITUDE, rising=True, lo=0, hi=mid),
        SunEvent.NOON: noon,
        SunEvent.ASR: _crossing(alt, asr_altitude(latitude, dec_noon), rising=False, lo=mid, hi=last),
        SunEvent.SUNSET: _crossing(alt, SUNRISE_ALTITUDE, rising=False, lo=mid, hi=last),
        SunEvent.DARK: _crossing(alt, CIVIL_TWILIGHT_ALTITUDE, rising=False, lo=mid, hi=last),
        SunEvent.YATSI: _crossing(alt, YATSI_ALTITUDE, rising=False, lo=mid, hi=last),
    }
    return {event: at(index) for event, index in events.items()}


def prayer_times(
    events: dict[SunEvent, datetime | None],
    temkin_minutes: dict[Prayer, float] = DIYANET_TEMKIN_MINUTES,
) -> dict[Prayer, datetime | None]:
    """Published-style prayer times: each astronomical moment plus its temkin."""
    out: dict[Prayer, datetime | None] = {}
    for prayer, event in _PRAYER_EVENT.items():
        moment = events[event]
        out[prayer] = None if moment is None else moment + timedelta(minutes=temkin_minutes[prayer])
    return out
