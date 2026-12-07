"""Root finding for "when does a body reach longitude X?" questions."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .provider import wrap180

#: Mean apparent solar motion, degrees per day.
SUN_MEAN_RATE = 0.98564736


class ConvergenceError(RuntimeError):
    pass


def solve_longitude(
    longitude_fn: Callable[[float | np.ndarray], float | np.ndarray],
    target_deg: float | np.ndarray,
    jd_guess: float | np.ndarray,
    *,
    rate_deg_per_day: float = SUN_MEAN_RATE,
    tol_deg: float = 1e-7,
    max_iter: int = 20,
) -> float | np.ndarray:
    """Find the TT Julian date(s) where ``longitude_fn`` equals ``target_deg``.

    Secant iteration seeded with the guess and a second point one mean-rate step
    away. Works element-wise on numpy arrays so many instants can be solved in one
    vectorised ephemeris call per iteration (used by the uncertain-birth-time scan).
    Intended for monotonic movers (the Sun); retrograde planets need bracketing.
    """
    scalar = np.ndim(jd_guess) == 0 and np.ndim(target_deg) == 0
    target = np.asarray(target_deg, dtype=float)
    x0 = np.atleast_1d(np.asarray(jd_guess, dtype=float))
    f0 = np.atleast_1d(wrap180(longitude_fn(_unwrap(x0, scalar)) - target))
    x1 = x0 - f0 / rate_deg_per_day
    f1 = np.atleast_1d(wrap180(longitude_fn(_unwrap(x1, scalar)) - target))

    for _ in range(max_iter):
        if np.all(np.abs(f1) < tol_deg):
            return _unwrap(x1, scalar)
        denom = f1 - f0
        safe = np.abs(denom) > 1e-15
        step = np.where(safe, f1 * (x1 - x0) / np.where(safe, denom, 1.0), f1 / rate_deg_per_day)
        x0, f0 = x1, f1
        x1 = x1 - step
        f1 = np.atleast_1d(wrap180(longitude_fn(_unwrap(x1, scalar)) - target))

    if np.all(np.abs(f1) < tol_deg):
        return _unwrap(x1, scalar)
    raise ConvergenceError(f"Longitude solver did not converge (max residual {np.max(np.abs(f1)):.3e}°).")


def _unwrap(arr: np.ndarray, scalar: bool) -> float | np.ndarray:
    return float(arr[0]) if scalar else arr
