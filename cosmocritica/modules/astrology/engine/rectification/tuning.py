"""Tuning the evidence weights on trial sessions whose true rising sign is known.

A trial ("calibration") session is a person who knows their birth time and used the finder
without it. Each such :class:`Case` holds the session's evidence, re-scored by the current
engine, and the true sign. A weight per evidence *kind* tempers every piece of that kind
(``Evidence.weight``): 0 ignores the kind, 1 keeps it as built, above 1 trusts it more.

The score is the mean log₂ share the posterior gives the true sign (a proper scoring rule:
it rewards confidence only when it is right). :func:`fit` walks the weights one kind at a
time over a fixed set of candidates and keeps a change only when it gains at least
``min_gain`` bits per session; :func:`cross_validate` fits on all but one fold and scores
the held-out fold, so a gain that exists only in the fitted sessions shows up as none.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from .evidence import Evidence
from .grid import Grid
from .posterior import infer

#: The kinds of evidence a weight applies to.
KINDS: tuple[str, ...] = ("anchor", "family", "event", "question")
#: Weights tried for each kind.
CANDIDATES: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0)
#: Bits per session a change must gain to be kept (guards against chasing noise).
MIN_GAIN_BITS = 0.005
ROUNDS = 3
MAX_WEIGHT = 3.0


@dataclass(frozen=True, eq=False)
class Case:
    grid: Grid
    evidence: tuple[Evidence, ...]
    truth: str  # the true rising sign (key)


def default_weights() -> dict[str, float]:
    return dict.fromkeys(KINDS, 1.0)


def clean_weights(weights: Mapping[str, object] | None) -> dict[str, float]:
    """Every kind present, each a number in [0, MAX_WEIGHT]; anything else falls back to 1."""
    out = default_weights()
    for kind in KINDS:
        value = (weights or {}).get(kind)
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            out[kind] = min(max(number, 0.0), MAX_WEIGHT)
    return out


def weighted(evidence: Iterable[Evidence], weights: Mapping[str, float]) -> list[Evidence]:
    """The evidence with each piece's weight multiplied by its kind's (unknown kinds keep theirs)."""
    out = []
    for item in evidence:
        factor = weights.get(item.kind, 1.0)
        out.append(item if factor == 1.0 else replace(item, weight=item.weight * factor))
    return out


def true_share(case: Case, weights: Mapping[str, float] | None = None) -> float:
    evidence = weighted(case.evidence, weights) if weights else list(case.evidence)
    return infer(case.grid, evidence).sign_shares().get(case.truth, 0.0)


def log_score(cases: Sequence[Case], weights: Mapping[str, float] | None = None) -> float:
    """Mean log₂ share of the true sign (0 is perfect; the floor keeps it finite)."""
    if not cases:
        raise ValueError("No cases to score.")
    return sum(math.log2(max(true_share(c, weights), 1e-12)) for c in cases) / len(cases)


def fit(
    cases: Sequence[Case],
    start: Mapping[str, float] | None = None,
    *,
    candidates: Sequence[float] = CANDIDATES,
    rounds: int = ROUNDS,
    min_gain: float = MIN_GAIN_BITS,
) -> dict[str, float]:
    """Coordinate ascent on the log score from ``start`` (all 1 by default)."""
    weights = clean_weights(start)
    best = log_score(cases, weights)
    present = {item.kind for case in cases for item in case.evidence}
    for _ in range(rounds):
        changed = False
        for kind in KINDS:
            if kind not in present:
                continue  # no data: leave the weight as it is
            for value in candidates:
                if value == weights[kind]:
                    continue
                trial = {**weights, kind: value}
                score = log_score(cases, trial)
                if score > best + min_gain:
                    best, weights, changed = score, trial, True
        if not changed:
            break
    return weights


def cross_validate(
    cases: Sequence[Case], start: Mapping[str, float] | None = None, *, folds: int = 5, **fit_options
) -> float:
    """Mean held-out gain (bits per session) of fitted weights over ``start``."""
    folds = min(folds, len(cases))
    if folds < 2:
        raise ValueError("Cross-validation needs at least two cases.")
    start = clean_weights(start)
    gains = []
    for k in range(folds):
        held = [c for i, c in enumerate(cases) if i % folds == k]
        train = [c for i, c in enumerate(cases) if i % folds != k]
        fitted = fit(train, start, **fit_options)
        gains.extend([_bits(c, fitted) - _bits(c, start) for c in held])
    return sum(gains) / len(gains)


def _bits(case: Case, weights: Mapping[str, float]) -> float:
    return math.log2(max(true_share(case, weights), 1e-12))


__all__ = [
    "CANDIDATES",
    "KINDS",
    "MAX_WEIGHT",
    "Case",
    "clean_weights",
    "cross_validate",
    "default_weights",
    "fit",
    "log_score",
    "true_share",
    "weighted",
]
