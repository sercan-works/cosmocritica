"""2060 Chiron from a JPL Horizons state table.

DE440s carries only the Sun, Moon and planets, so Chiron comes from a separate table:
barycentric ICRF positions and velocities (au, au/day) on a uniform TDB grid, built from
the JPL Horizons small-body solution by ``tools/data/build_chiron_table.py``. Between grid
points the state is interpolated with cubic Hermite polynomials (position + velocity).

:class:`ChironVector` plugs the table into Skyfield's vector machinery, so Chiron is
observed exactly like a planet: light-time, aberration and light deflection included.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np
from skyfield.vectorlib import VectorFunction

from .provider import OutOfRangeError

DATA_FILE = Path(__file__).resolve().parent / "data" / "chiron.npz"

#: NAIF ID of 2060 Chiron.
NAIF_ID = 2002060


class ChironTable:
    """Lazily loaded, thread-safe state table."""

    def __init__(self, path: Path | str = DATA_FILE):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            with np.load(self._path, allow_pickle=False) as data:
                self.jd0 = float(data["jd0"])
                self.step = float(data["step"])
                self.pos = np.ascontiguousarray(data["pos"], dtype=float)
                self.vel = np.ascontiguousarray(data["vel"], dtype=float)
                self.meta = json.loads(str(data["meta"]))
            self._loaded = True

    @property
    def range_tdb(self) -> tuple[float, float]:
        self._ensure_loaded()
        return self.jd0, self.jd0 + self.step * (len(self.pos) - 1)

    def state(self, whole: float | np.ndarray, fraction: float | np.ndarray = 0.0):
        """Position (au) and velocity (au/day) at TDB Julian date ``whole + fraction``.

        Returns arrays shaped ``(3,)`` for a scalar date and ``(3, n)`` for ``n`` dates,
        matching Skyfield's layout.
        """
        self._ensure_loaded()
        scalar = np.ndim(whole) == 0 and np.ndim(fraction) == 0
        # Subtract the epoch before adding the fraction to keep full float64 precision.
        x = np.atleast_1d((np.asarray(whole, dtype=float) - self.jd0 + np.asarray(fraction)) / self.step)
        last = len(self.pos) - 1
        if x.min() < 0.0 or x.max() > last:
            raise OutOfRangeError("Requested instant is outside the Chiron table span.")
        i = np.minimum(np.floor(x).astype(int), last - 1)
        s = x - i
        h = self.step
        p0, p1 = self.pos[i].T, self.pos[i + 1].T
        v0, v1 = self.vel[i].T * h, self.vel[i + 1].T * h
        s2, s3 = s * s, s * s * s
        pos = (2 * s3 - 3 * s2 + 1) * p0 + (s3 - 2 * s2 + s) * v0 + (3 * s2 - 2 * s3) * p1 + (s3 - s2) * v1
        vel = (
            (6 * s2 - 6 * s) * p0 + (3 * s2 - 4 * s + 1) * v0 + (6 * s - 6 * s2) * p1 + (3 * s2 - 2 * s) * v1
        ) / h
        if scalar:
            return pos[:, 0], vel[:, 0]
        return pos, vel


class ChironVector(VectorFunction):
    """Chiron relative to the Solar System Barycenter, for ``earth.at(t).observe(...)``."""

    center = 0
    target = NAIF_ID
    vector_name = "2060 Chiron (JPL Horizons table)"
    center_name = "0 SOLAR SYSTEM BARYCENTER"
    target_name = "2002060 CHIRON"
    ephemeris = None

    def __init__(self, table: ChironTable):
        self.table = table

    def _at(self, t):
        pos, vel = self.table.state(t.whole, t.tdb_fraction)
        return pos, vel, None, None
