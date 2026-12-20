"""Evidence: a log-likelihood per slice, with a bounded say in the result.

Only ratios between slices matter, so each piece is shifted to put its best slice at 0
and floored at ``-log(max_ratio)``: no single answer can make one slice more than
``max_ratio`` times likelier than another. ``weight`` tempers a source whose answers we
trust less (calibration data later tunes both). Memories of the time of day are bounded
differently, by the chance they are wrong (``error_rate`` in :func:`soft_windows`).

Builders for concrete sources (birth-story anchors, questions, life events, family
charts) produce :class:`Evidence` through the primitives here: a per-category
likelihood (:func:`categorical`) and soft time windows (:func:`soft_windows`).
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from .grid import Grid

#: Default cap on how much likelier one slice can be than another, from one piece.
DEFAULT_MAX_RATIO = 4.0


@dataclass(frozen=True, eq=False)
class Evidence:
    #: Stable id (``"anchor:asr-news"``, ``"q:first-impression"``…): the ledger reports by it.
    key: str
    #: Source family: ``anchor``, ``question``, ``event``, ``family``…
    kind: str
    #: Natural-log likelihood per slice; ``-inf`` allowed where the slice is ruled out.
    loglik: np.ndarray
    weight: float = 1.0
    max_ratio: float = DEFAULT_MAX_RATIO
    #: JSON-serialisable context for the explanation (question, answer, source…).
    meta: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        loglik = np.asarray(self.loglik, dtype=float)
        if loglik.ndim != 1:
            raise ValueError("loglik must be one-dimensional.")
        if np.isnan(loglik).any() or np.isposinf(loglik).any():
            raise ValueError("loglik must not contain NaN or +inf.")
        if not np.isfinite(loglik).any():
            raise ValueError("loglik must keep at least one slice possible.")
        if not (math.isfinite(self.weight) and self.weight >= 0):
            raise ValueError("weight must be a finite number ≥ 0.")
        if math.isnan(self.max_ratio) or self.max_ratio < 1:
            raise ValueError("max_ratio must be a number ≥ 1 (inf: no cap).")
        object.__setattr__(self, "loglik", loglik)
        object.__setattr__(self, "meta", dict(self.meta))

    def contribution(self) -> np.ndarray:
        """Tempered log-likelihood relative to the best slice, floored at ``-log(max_ratio)``."""
        if self.weight == 0 or self.max_ratio == 1:
            return np.zeros_like(self.loglik)
        scaled = self.weight * self.loglik
        scaled = scaled - scaled[np.isfinite(scaled)].max()
        return np.maximum(scaled, -math.log(self.max_ratio))


def categorical(
    key: str,
    kind: str,
    categories: np.ndarray,
    likelihood: Mapping[Hashable, float],
    *,
    default: float | None = None,
    weight: float = 1.0,
    max_ratio: float = DEFAULT_MAX_RATIO,
    meta: Mapping[str, object] | None = None,
) -> Evidence:
    """Evidence from ``P(answer | category)``, looked up for each slice's category.

    ``categories`` is per slice (``grid.asc_sign``, ``grid.house("sun")``…); a category
    missing from ``likelihood`` takes ``default`` (an error when there is none).
    """
    values, inverse = np.unique(np.asarray(categories), return_inverse=True)
    table = []
    for value in values.tolist():
        p = likelihood.get(value, default)
        if p is None:
            raise KeyError(f"No likelihood for category {value!r} and no default.")
        if not (math.isfinite(p) and p > 0):
            raise ValueError(f"Likelihood for {value!r} must be a finite number > 0.")
        table.append(p)
    return Evidence(
        key=key,
        kind=kind,
        loglik=np.log(np.array(table, dtype=float))[inverse],
        weight=weight,
        max_ratio=max_ratio,
        meta=meta or {},
    )


def _log_sigmoid(x: np.ndarray) -> np.ndarray:
    return -np.logaddexp(0.0, -x)


def soft_interval(
    key: str,
    kind: str,
    grid: Grid,
    *,
    start: datetime | None = None,
    end: datetime | None = None,
    softness_minutes: float = 10.0,
    weight: float = 1.0,
    max_ratio: float = DEFAULT_MAX_RATIO,
    meta: Mapping[str, object] | None = None,
) -> Evidence:
    """The birth fell after ``start`` and/or before ``end``, with logistic edges.

    Memory is fuzzy, so the edges are soft: ``softness_minutes`` is the logistic scale
    (a slice that far on the wrong side keeps about a quarter of the inside weight
    before the ``max_ratio`` floor).
    """
    return soft_windows(
        key,
        kind,
        grid,
        [(start, end)],
        softness_minutes=softness_minutes,
        weight=weight,
        max_ratio=max_ratio,
        meta=meta,
    )


#: A time window; either bound may be open (``None``), not both.
Window = tuple[datetime | None, datetime | None]


#: Resolution of the time axis a fallible memory is normalised over.
SPAN_STEP_MINUTES = 2.0


def _window_loglik(
    t: np.ndarray, bounds: Sequence[tuple[float | None, float | None]], offsets: np.ndarray, softness: float
) -> np.ndarray:
    """Log of the share of offsets that put (t + offset) inside one of the windows, softly."""
    moment = t[:, None] + offsets[None, :]
    per_window = []
    for start, end in bounds:
        loglik = np.zeros_like(moment)
        if start is not None:
            loglik += _log_sigmoid((moment - start) / softness)
        if end is not None:
            loglik += _log_sigmoid((end - moment) / softness)
        per_window.append(loglik)
    inside = np.logaddexp.reduce(np.stack(per_window), axis=0)
    return np.logaddexp.reduce(inside, axis=1) - math.log(len(offsets))


def soft_windows(
    key: str,
    kind: str,
    grid: Grid,
    windows: Sequence[Window],
    *,
    offsets_minutes: Sequence[float] = (0.0,),
    softness_minutes: float = 10.0,
    error_rate: float | None = None,
    span: tuple[datetime, datetime] | None = None,
    weight: float = 1.0,
    max_ratio: float = DEFAULT_MAX_RATIO,
    meta: Mapping[str, object] | None = None,
) -> Evidence:
    """A remembered moment fell inside one of ``windows``; that moment is the birth plus an offset.

    ``offsets_minutes`` are equally likely values of (moment − birth): ``0`` when the
    memory times the birth itself, positive when it times the news arriving afterwards,
    negative when it times labour beginning before. The windows should not overlap
    (a night window split at midnight, say): their likelihoods add.

    With ``error_rate`` the memory is weighed as fallible rather than capped: right with
    probability ``1 − error_rate`` (the birth then falls where the windows allow within
    ``span``, the grid's window unless given), wrong otherwise (the birth then falls
    anywhere in ``span``). A narrow window so counts for more than a wide one, and
    ``max_ratio`` is not applied.
    """
    if not windows:
        raise ValueError("Give at least one window.")
    if not (math.isfinite(softness_minutes) and softness_minutes > 0):
        raise ValueError("softness_minutes must be a finite number > 0.")
    offsets = np.asarray(offsets_minutes, dtype=float)
    if offsets.ndim != 1 or not len(offsets) or not np.isfinite(offsets).all():
        raise ValueError("offsets_minutes must be a non-empty list of finite numbers.")
    bounds = []
    for start, end in windows:
        if start is None and end is None:
            raise ValueError("Give a start, an end or both.")
        if start is not None and end is not None and end <= start:
            raise ValueError("The interval must end after it starts.")
        bounds.append(
            (
                None if start is None else grid.offset_minutes(start),
                None if end is None else grid.offset_minutes(end),
            )
        )
    loglik = _window_loglik(grid.minutes, bounds, offsets, softness_minutes)
    if error_rate is None:
        return Evidence(
            key=key, kind=kind, loglik=loglik, weight=weight, max_ratio=max_ratio, meta=meta or {}
        )

    if not 0 < error_rate < 1:
        raise ValueError("error_rate must be in (0, 1).")
    first, last = span or (grid.start_utc, grid.end_utc)
    axis = np.arange(grid.offset_minutes(first), grid.offset_minutes(last) + 1e-9, SPAN_STEP_MINUTES)
    if len(axis) < 2:
        raise ValueError("The span must be longer than one step.")
    share = float(np.exp(_window_loglik(axis, bounds, offsets, softness_minutes)).mean())
    if share < 1e-9:
        raise ValueError("The remembered windows fall outside the span.")
    # Density relative to a uniform birth over the span: (1 − ε)·inside/share + ε.
    mixed = np.log((1 - error_rate) * np.exp(loglik) / share + error_rate)
    return Evidence(key=key, kind=kind, loglik=mixed, weight=weight, max_ratio=math.inf, meta=meta or {})
