import json

import numpy as np
import pytest

from cosmocritica.modules.astrology.engine.rectification import categorical, explain


def test_report_shape_and_json(make_grid):
    grid = make_grid()
    answer = categorical(
        "q:first", "question", grid.asc_sign, {"virgo": 3.0}, default=1.0, meta={"answer": "a"}
    )
    report = explain(grid, [answer])
    json.dumps(report)
    assert report["signs"][0]["sign"] == "virgo"
    assert sum(item["p"] for item in report["signs"]) == pytest.approx(1.0, abs=1e-3)
    assert report["ranges"]
    assert report["evidence"][0]["meta"] == {"answer": "a"}
    assert report["contrast"]["leader"] == "virgo"


def test_shift_shows_who_gained_and_who_lost(make_grid):
    grid = make_grid()
    answer = categorical("q", "question", grid.asc_sign, {"virgo": 3.0}, default=1.0)
    (entry,) = explain(grid, [answer])["evidence"]
    assert entry["shift"]["virgo"] > 0
    assert all(v < 0 for sign, v in entry["shift"].items() if sign != "virgo")
    assert sum(entry["shift"].values()) == pytest.approx(0.0, abs=1e-3)


def test_contrast_ranks_the_deciding_evidence_first(make_grid):
    grid = make_grid()
    deciding = categorical("deciding", "question", grid.asc_sign, {"virgo": 3.0, "libra": 1.0}, default=1.0)
    neutral = categorical("neutral", "question", grid.asc_sign, {"virgo": 2.0, "libra": 2.0}, default=1.0)
    background = categorical(
        "background", "question", grid.asc_sign, {"virgo": 2.0, "libra": 2.0}, default=0.5
    )
    report = explain(grid, [neutral, deciding, background], floor=0)
    assert report["contrast"]["leader"] == "virgo"
    assert report["contrast"]["runner_up"] == "libra"
    factors = report["contrast"]["factors"]
    assert factors[0]["key"] == "deciding"
    assert factors[0]["log_odds"] > 0.5
    assert {f["key"]: f["log_odds"] for f in factors}["neutral"] == pytest.approx(0.0, abs=1e-3)


def test_no_evidence_and_single_sign_windows(make_grid):
    report = explain(make_grid(), [])
    assert report["evidence"] == []
    assert report["contrast"]["factors"] == []
    only_virgo = make_grid(np.full(30, 165.0))
    assert explain(only_virgo, [])["contrast"] is None


def test_duplicate_keys_are_rejected(make_grid):
    grid = make_grid()
    answer = categorical("q", "question", grid.asc_sign, {"virgo": 3.0}, default=1.0)
    with pytest.raises(ValueError, match="unique"):
        explain(grid, [answer, answer])
