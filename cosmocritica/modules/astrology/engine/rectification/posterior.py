"""Combine evidence into a probability per slice, then read signs and time ranges off it.

The prior is uniform in time unless given, which already hands each rising sign its
share of the day (at Istanbul's latitude Virgo rises for about 2½ hours, Aries for
about one). A ``floor`` share of the prior is mixed back in at the end, so no slice the
prior allows, and so no sign that rises in the window, ever reaches zero.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from ..data.signs import SIGNS
from .evidence import Evidence
from .grid import Grid

#: Share of the prior mixed back into the posterior.
DEFAULT_FLOOR = 0.01

_ZODIAC_ORDER = {sign: i for i, sign in enumerate(SIGNS)}


@dataclass(frozen=True)
class TimeRange:
    start: datetime
    end: datetime
    p: float

    def to_dict(self) -> dict:
        return {"start": self.start.isoformat(), "end": self.end.isoformat(), "p": round(self.p, 4)}


@dataclass(frozen=True, eq=False)
class Posterior:
    grid: Grid
    #: Probability per slice; sums to 1.
    probs: np.ndarray

    def sign_shares(self) -> dict[str, float]:
        """Probability of each rising sign, most likely first (zodiac order breaks ties)."""
        shares: dict[str, float] = {}
        for sign, p in zip(self.grid.asc_sign.tolist(), self.probs.tolist(), strict=True):
            shares[sign] = shares.get(sign, 0.0) + p
        ranked = sorted((item for item in shares.items() if item[1] > 0), key=_rank)
        return dict(ranked)

    def credible_ranges(self, mass: float = 0.8) -> list[TimeRange]:
        """The likeliest slices holding at least ``mass`` of the probability, as time ranges.

        A highest-density region: every slice at least as likely as the one that reaches
        ``mass``. Slices tied with it all count, so a flat stretch is never cut at an
        arbitrary point (with no evidence the answer is the whole window), and the ranges
        may hold more than ``mass``.
        """
        if not 0 < mass <= 1:
            raise ValueError("mass must be in (0, 1].")
        order = np.argsort(-self.probs, kind="stable")
        cumulative = np.cumsum(self.probs[order])
        count = min(int(np.searchsorted(cumulative, mass - 1e-12)) + 1, self.grid.n)
        cutoff = self.probs[order[count - 1]]
        chosen = np.flatnonzero(self.probs >= cutoff * (1 - 1e-9))
        runs = np.split(chosen, np.flatnonzero(np.diff(chosen) > 1) + 1)
        times = self.grid.times_utc
        return [
            TimeRange(start=times[run[0]], end=times[run[-1]], p=float(self.probs[run].sum())) for run in runs
        ]

    def entropy_bits(self) -> float:
        p = self.probs[self.probs > 0]
        return float(-(p * np.log2(p)).sum())


def _rank(item: tuple[str, float]) -> tuple[float, int]:
    sign, p = item
    return -p, _ZODIAC_ORDER[sign]


def _normalized_prior(grid: Grid, prior: np.ndarray | None) -> np.ndarray:
    if prior is None:
        return np.full(grid.n, 1.0 / grid.n)
    prior = np.asarray(prior, dtype=float)
    if prior.shape != (grid.n,):
        raise ValueError("The prior must have one value per slice.")
    if not np.isfinite(prior).all() or (prior < 0).any() or prior.sum() <= 0:
        raise ValueError("The prior must be finite, non-negative and not all zero.")
    return prior / prior.sum()


def infer(
    grid: Grid,
    evidence: Sequence[Evidence] = (),
    *,
    prior: np.ndarray | None = None,
    floor: float = DEFAULT_FLOOR,
) -> Posterior:
    if not 0 <= floor < 1:
        raise ValueError("floor must be in [0, 1).")
    base = _normalized_prior(grid, prior)
    with np.errstate(divide="ignore"):
        log_p = np.log(base)
    for item in evidence:
        if item.loglik.shape != (grid.n,):
            raise ValueError(f"Evidence {item.key!r} does not have one value per slice.")
        log_p = log_p + item.contribution()
    log_p -= log_p.max()
    probs = np.exp(log_p)
    probs /= probs.sum()
    probs = (1 - floor) * probs + floor * base
    return Posterior(grid=grid, probs=probs / probs.sum())


def log_odds(shares: dict[str, float], a: str, b: str) -> float | None:
    pa, pb = shares.get(a, 0.0), shares.get(b, 0.0)
    if pa <= 0 or pb <= 0:
        return None
    return math.log(pa / pb)
