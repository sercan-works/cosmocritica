"""Fitting evidence weights on cases whose true sign is known (synthetic grids, no ephemeris)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from cosmocritica.modules.astrology.engine.data.signs import SIGNS
from cosmocritica.modules.astrology.engine.rectification import Evidence, infer, tuning


def towards(kind: str, grid, sign: str, key: str, strength: float = 2.0) -> Evidence:
    """Evidence that favours every slice of ``sign`` by ``exp(strength)``."""
    loglik = np.where(grid.asc_sign == sign, 0.0, -strength)
    return Evidence(key=key, kind=kind, loglik=loglik, max_ratio=math.inf)


def case(grid, truth: str, *, anchor: str, question: str) -> tuning.Case:
    evidence = (
        towards("anchor", grid, anchor, "a"),
        towards("question", grid, question, "q", strength=1.0),
    )
    return tuning.Case(grid=grid, evidence=evidence, truth=truth)


def signs_cycle(n: int):
    return [SIGNS[i % len(SIGNS)] for i in range(n)]


def test_clean_weights_fills_and_clamps():
    assert tuning.clean_weights(None) == dict.fromkeys(tuning.KINDS, 1.0)
    cleaned = tuning.clean_weights({"anchor": "2", "family": -1, "event": 99, "question": "x", "other": 5})
    assert cleaned == {"anchor": 2.0, "family": 0.0, "event": 3.0, "question": 1.0}


def test_weighted_tempers_each_kind(make_grid):
    grid = make_grid()
    items = [towards("anchor", grid, "aries", "a"), towards("question", grid, "leo", "q")]
    out = tuning.weighted(items, {"anchor": 0.5, "question": 1.0})
    assert out[0].weight == 0.5
    assert out[1] is items[1]  # untouched at 1
    assert items[0].weight == 1.0  # the input is not changed


def test_all_weights_zero_is_the_prior(make_grid):
    grid = make_grid(counts=[40, 20, *([30] * 10)])
    item = case(grid, "aries", anchor="leo", question="leo")
    silent = dict.fromkeys(tuning.KINDS, 0.0)
    assert tuning.true_share(item, silent) == pytest.approx(infer(grid).sign_shares()["aries"])
    assert tuning.log_score([item], silent) == pytest.approx(math.log2(40 / 360))


def test_fit_trusts_what_was_right_and_drops_what_misled(make_grid):
    grid = make_grid()
    # The anchor always points at the true sign, the question always at the next one.
    cases = [
        case(grid, truth, anchor=truth, question=SIGNS[(SIGNS.index(truth) + 1) % 12])
        for truth in signs_cycle(24)
    ]
    start = tuning.default_weights()
    fitted = tuning.fit(cases, start)
    assert fitted["anchor"] > 1.0
    assert fitted["question"] == 0.0
    assert fitted["family"] == fitted["event"] == 1.0  # no data: unchanged
    assert tuning.log_score(cases, fitted) > tuning.log_score(cases, start)
    assert tuning.cross_validate(cases, start, folds=4) > 0


def test_noise_does_not_move_the_weights(make_grid):
    grid = make_grid()
    # Half the time each kind is right, half the time wrong: no change is worth keeping.
    cases = []
    for i, truth in enumerate(signs_cycle(24)):
        other = SIGNS[(SIGNS.index(truth) + 5) % 12]
        right, wrong = (truth, other) if i % 2 else (other, truth)
        cases.append(case(grid, truth, anchor=right, question=wrong))
    fitted = tuning.fit(cases, tuning.default_weights(), min_gain=0.05)
    assert tuning.log_score(cases, fitted) >= tuning.log_score(cases, tuning.default_weights())


def test_scoring_needs_cases(make_grid):
    with pytest.raises(ValueError, match="No cases"):
        tuning.log_score([])
    with pytest.raises(ValueError, match="two cases"):
        tuning.cross_validate([case(make_grid(), "aries", anchor="aries", question="aries")])
