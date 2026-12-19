"""Skyfield + NASA JPL DE440s ephemeris provider (MIT licensed stack).

Positions are *apparent* (light-time, aberration, deflection), *geocentric* and
referred to the *true ecliptic and equinox of date* — i.e. tropical longitudes,
the convention used by Human Design and Western astrology.

Outer planets use their system barycenters (DE440s carries no planet-centre
segments for Mars…Pluto); the offset is well under an arcsecond. Chiron comes from a
JPL Horizons table (see :mod:`.chiron`) and is observed through the same pipeline.
Analytic points (mean node, mean Lilith) get nutation in longitude added so that they
share the planets' true equinox of date.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from skyfield.api import Loader, load_file
from skyfield.constants import ASEC2RAD
from skyfield.framelib import ecliptic_frame
from skyfield.nutationlib import iau2000a_radians, mean_obliquity

from .bodies import DERIVED_OPPOSITES, Body
from .chiron import DATA_FILE as CHIRON_DATA_FILE
from .chiron import ChironTable, ChironVector
from .provider import NodeMode, OutOfRangeError, normalize, opposite

KERNEL_FILENAME = "de440s.bsp"

_KERNEL_TARGETS: dict[Body, str] = {
    Body.SUN: "sun",
    Body.MOON: "moon",
    Body.MERCURY: "mercury barycenter",
    Body.VENUS: "venus barycenter",
    Body.MARS: "mars barycenter",
    Body.JUPITER: "jupiter barycenter",
    Body.SATURN: "saturn barycenter",
    Body.URANUS: "uranus barycenter",
    Body.NEPTUNE: "neptune barycenter",
    Body.PLUTO: "pluto barycenter",
}

# J2000.0 epoch as a TT Julian date.
_J2000 = 2451545.0

#: Start of the modern UTC system (leap seconds). Earlier civil time is treated as UT1.
UTC_EPOCH = datetime(1972, 1, 1, tzinfo=UTC)


def mean_node_longitude(jd_tt: float | np.ndarray) -> float | np.ndarray:
    """Mean lunar ascending node (Meeus, *Astronomical Algorithms*, 2nd ed., eq. 47.7)."""
    t = (np.asarray(jd_tt) - _J2000) / 36525.0
    omega = 125.0445479 - 1934.1362891 * t + 0.0020754 * t**2 + t**3 / 467441.0 - t**4 / 60616000.0
    return normalize(omega)


#: Mean inclination of the lunar orbit to the ecliptic (degrees).
MOON_MEAN_INCLINATION = 5.1453964


def mean_lilith_longitude(jd_tt: float | np.ndarray) -> float | np.ndarray:
    """Black Moon Lilith: the mean lunar apogee, projected onto the ecliptic (mean equinox of date).

    The apogee is 180° from the mean perigee (ELP-2000/82 polynomial). It lies on the
    Moon's orbit, ~5.15° off the ecliptic, so it is projected through the mean node;
    skipping the projection would be off by up to ~7′.
    """
    t = (np.asarray(jd_tt) - _J2000) / 36525.0
    perigee = 83.3532465 + 4069.0137287 * t - 0.0103200 * t**2 - t**3 / 80053.0 + t**4 / 18999000.0
    node = mean_node_longitude(jd_tt)
    u = np.radians(perigee + 180.0 - node)
    inclination = np.radians(MOON_MEAN_INCLINATION)
    return normalize(node + np.degrees(np.arctan2(np.sin(u) * np.cos(inclination), np.cos(u))))


class SkyfieldProvider:
    """Thread-safe, lazily loaded provider. One instance per process is enough."""

    id = "skyfield-de440s"

    def __init__(self, kernel_path: Path | str, chiron_path: Path | str = CHIRON_DATA_FILE):
        self._path = Path(kernel_path)
        self._lock = threading.Lock()
        self._eph = None
        self._ts = None
        self._range: tuple[float, float] | None = None
        self._chiron = ChironVector(ChironTable(chiron_path))

    # -- loading -----------------------------------------------------------------
    def _ensure_loaded(self) -> None:
        if self._eph is not None:
            return
        with self._lock:
            if self._eph is not None:
                return
            if not self._path.exists():
                raise FileNotFoundError(
                    f"Ephemeris kernel not found at {self._path}. Run `manage.py fetch_ephemeris`."
                )
            ts = Loader(str(self._path.parent), verbose=False).timescale(builtin=True)
            eph = load_file(str(self._path))
            segments = list(eph.spk.segments)
            self._range = (
                max(seg.start_jd for seg in segments),
                min(seg.end_jd for seg in segments),
            )
            self._ts = ts
            self._eph = eph

    @property
    def valid_range_tt(self) -> tuple[float, float]:
        self._ensure_loaded()
        assert self._range is not None
        return self._range

    # -- time --------------------------------------------------------------------
    def to_tt(self, when: datetime) -> float:
        """Civil instant → TT Julian date.

        From 1972 civil time is UTC (atomic seconds + leap seconds). Before 1972 there
        was no UTC: civil clocks followed mean solar time (≈ UT1), so the instant is
        read as UT1 and converted with ΔT. Treating it as UTC would freeze TT−UT at the
        1972 value and shift historical births by up to ~45 s.
        """
        if when.tzinfo is None:
            raise ValueError("Naive datetimes are not accepted; pass an aware UTC datetime.")
        self._ensure_loaded()
        when = when.astimezone(UTC)
        if when < UTC_EPOCH:
            seconds = when.second + when.microsecond / 1e6
            return float(self._ts.ut1(when.year, when.month, when.day, when.hour, when.minute, seconds).tt)
        return float(self._ts.from_datetime(when).tt)

    def to_utc(self, jd_tt: float) -> datetime:
        """Inverse of :meth:`to_tt` (UT1 before 1972, UTC afterwards)."""
        self._ensure_loaded()
        t = self._ts.tt_jd(float(jd_tt))
        utc = t.utc_datetime()
        if utc >= UTC_EPOCH:
            return utc
        year, month, day, hour, minute, second = t.ut1_calendar()
        whole = int(second)
        micro = round((second - whole) * 1e6)
        base = datetime(int(year), int(month), int(day), int(hour), int(minute), tzinfo=UTC)
        return base + timedelta(seconds=whole, microseconds=micro)

    def check_range(self, jd_tt: float | np.ndarray) -> None:
        start, end = self.valid_range_tt
        arr = np.atleast_1d(jd_tt)
        # One day of margin: TT vs TDB and light-time lookups slightly before the instant.
        if arr.min() < start + 1.0 or arr.max() > end - 1.0:
            raise OutOfRangeError("Requested instant is outside the DE440s ephemeris span (1849–2150).")

    # -- positions ---------------------------------------------------------------
    def longitudes(
        self,
        jd_tt: float | np.ndarray,
        bodies: Iterable[Body],
        node_mode: NodeMode = NodeMode.TRUE,
    ) -> dict[Body, float | np.ndarray]:
        self._ensure_loaded()
        self.check_range(jd_tt)
        wanted = set(bodies)
        scalar = np.ndim(jd_tt) == 0
        t = self._ts.tt_jd(jd_tt)
        eph = self._eph

        # Derived bodies need their source body computed first.
        lookup = {DERIVED_OPPOSITES.get(b, b) for b in wanted}
        out: dict[Body, float | np.ndarray] = {}

        observed = [b for b in lookup if b in _KERNEL_TARGETS or b is Body.CHIRON]
        if observed:
            observer = eph["earth"].at(t)
            for body in observed:
                target = self._chiron if body is Body.CHIRON else eph[_KERNEL_TARGETS[body]]
                _lat, lon, _dist = observer.observe(target).apparent().frame_latlon(ecliptic_frame)
                out[body] = lon.degrees

        mean_node = Body.NORTH_NODE in lookup and node_mode == NodeMode.MEAN
        if mean_node or Body.LILITH in lookup:
            d_psi = np.degrees(iau2000a_radians(t)[0])
            if mean_node:
                out[Body.NORTH_NODE] = normalize(mean_node_longitude(t.tt) + d_psi)
            if Body.LILITH in lookup:
                out[Body.LILITH] = normalize(mean_lilith_longitude(t.tt) + d_psi)
        if Body.NORTH_NODE in lookup and not mean_node:
            out[Body.NORTH_NODE] = self._true_node(t)

        for derived, source in DERIVED_OPPOSITES.items():
            if derived in wanted:
                out[derived] = opposite(out[source])

        result = {b: out[b] for b in wanted}
        if scalar:
            return {b: float(v) for b, v in result.items()}
        return result

    def sun_longitude(self, jd_tt: float | np.ndarray) -> float | np.ndarray:
        return self.longitudes(jd_tt, [Body.SUN])[Body.SUN]

    # -- Earth orientation (for houses and angles) --------------------------------
    def true_obliquity(self, jd_tt: float | np.ndarray) -> float | np.ndarray:
        self._ensure_loaded()
        t = self._ts.tt_jd(jd_tt)
        _d_psi, d_eps = iau2000a_radians(t)
        eps = np.degrees(mean_obliquity(t.tdb) * ASEC2RAD + d_eps)
        return float(eps) if np.ndim(jd_tt) == 0 else eps

    def sidereal_time(self, jd_tt: float | np.ndarray) -> float | np.ndarray:
        """GAST from UT1, which Skyfield derives from TT with its ΔT model."""
        self._ensure_loaded()
        gast = normalize(self._ts.tt_jd(jd_tt).gast * 15.0)
        return float(gast) if np.ndim(jd_tt) == 0 else gast

    def _true_node(self, t) -> float | np.ndarray:
        """Osculating ascending node of the Moon's geocentric orbit.

        The orbital angular momentum h = r × v is normal to the instantaneous orbit
        plane; the ascending node points along ẑ × h = (−h_y, h_x, 0) in the ecliptic
        frame, so λ = atan2(h_x, −h_y).
        """
        geo_moon = (self._eph["moon"] - self._eph["earth"]).at(t)
        r, v = geo_moon.frame_xyz_and_velocity(ecliptic_frame)
        h = np.cross(r.au, v.au_per_d, axis=0)
        return normalize(np.degrees(np.arctan2(h[0], -h[1])))
