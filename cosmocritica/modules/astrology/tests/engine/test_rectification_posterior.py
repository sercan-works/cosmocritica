import math
from datetime import datetime, timedelta

import numpy as np
import pytest

from cosmocritica.modules.astrology.engine.data.signs import SIGNS
from cosmocritica.modules.astrology.engine.rectification import Evidence, categorical, infer, soft_interval

from .conftest import GRID_START

FAVOUR_VIRGO = {"virgo": 100.0}


def at(minutes: float) -> datetime:
    return GRID_START + timedelta(minutes=minutes)


def test_no_evidence_gives_each_sign_its_share_of_the_window(make_grid):
    counts = [10, 15, 20, 25, 30, 35, 35, 30, 25, 20, 15, 10]
    shares = infer(make_grid(counts=counts)).sign_shares()
    total = sum(counts)
    for sign, count in zip(SIGNS, counts, strict=True):
        assert shares[sign] == pytest.approx(count / total)
    assert list(shares)[:2] == ["virgo", "libra"]  # equal shares: zodiac order breaks the tie


def test_one_answer_cannot_move_a_slice_more_than_max_ratio(make_grid):
    grid = make_grid()
    answer = categorical("q", "question", grid.asc_sign, FAVOUR_VIRGO, default=1.0, max_ratio=4.0)
    probs = infer(grid, [answer], floor=0).probs
    virgo, aries = probs[grid.asc_sign == "virgo"], probs[grid.asc_sign == "aries"]
    assert virgo[0] / aries[0] == pytest.approx(4.0)


def test_floor_keeps_every_rising_sign_possible(make_grid):
    grid = make_grid()
    against_aries = [
        categorical(f"q{i}", "question", grid.asc_sign, {"aries": 1e-9}, default=1.0) for i in range(12)
    ]
    shares = infer(grid, against_aries, floor=0.01).sign_shares()
    assert shares["aries"] >= 0.01 / 12 * 0.999
    assert shares["aries"] < 0.002


def test_weight_scales_and_zero_weight_ignores(make_grid):
    grid = make_grid()
    uniform = infer(grid).probs
    muted = categorical("q", "question", grid.asc_sign, FAVOUR_VIRGO, default=1.0, weight=0.0)
    np.testing.assert_allclose(infer(grid, [muted]).probs, uniform)
    half = categorical("q", "question", grid.asc_sign, {"virgo": 2.0}, default=1.0, weight=0.5)
    probs = infer(grid, [half], floor=0).probs
    assert probs[grid.asc_sign == "virgo"][0] / probs[0] == pytest.approx(math.sqrt(2))


def test_order_and_constant_offsets_do_not_matter(make_grid):
    grid = make_grid()
    a = categorical("a", "question", grid.asc_sign, FAVOUR_VIRGO, default=1.0)
    b = soft_interval("b", "anchor", grid, start=at(300), end=at(600))
    shifted = Evidence(key="b", kind="anchor", loglik=b.loglik + 7.0)
    np.testing.assert_allclose(infer(grid, [a, b]).probs, infer(grid, [b, a]).probs)
    np.testing.assert_allclose(infer(grid, [a, b]).probs, infer(grid, [a, shifted]).probs)


def test_soft_interval_weights_inside_over_outside(make_grid):
    grid = make_grid()
    between = soft_interval(
        "x", "anchor", grid, start=at(400), end=at(600), softness_minutes=5, max_ratio=100
    )
    probs = infer(grid, [between], floor=0).probs
    inside, outside = probs[int(500 / 4)], probs[int(1000 / 4)]
    assert inside / outside == pytest.approx(100.0, rel=1e-3)
    edge = probs[int(400 / 4)]  # exactly on the edge: half the inside weight
    assert edge / inside == pytest.approx(0.5, rel=0.01)


def test_open_ended_interval(make_grid):
    grid = make_grid()
    after = soft_interval("x", "anchor", grid, start=at(600), max_ratio=10)
    probs = infer(grid, [after], floor=0).probs
    assert probs[-1] / probs[0] == pytest.approx(10.0, rel=1e-3)
    assert probs[int(900 / 4)] == pytest.approx(probs[-1], rel=1e-6)


def test_ruled_out_slices_stay_possible_but_a_zero_prior_excludes(make_grid):
    grid = make_grid()
    loglik = np.where(grid.asc_sign == "aries", -np.inf, 0.0)
    impossible = Evidence(key="x", kind="anchor", loglik=loglik, max_ratio=1e6)
    assert infer(grid, [impossible], floor=0).sign_shares()["aries"] > 0
    prior = np.where(grid.asc_sign == "aries", 0.0, 1.0)
    assert "aries" not in infer(grid, prior=prior).sign_shares()


def test_credible_ranges_follow_the_evidence(make_grid):
    grid = make_grid()
    window = soft_interval("x", "anchor", grid, start=at(100), end=at(200), softness_minutes=2, max_ratio=1e4)
    ranges = infer(grid, [window]).credible_ranges(0.8)
    assert len(ranges) == 1
    (best,) = ranges
    assert best.p >= 0.8
    assert at(96) <= best.start <= at(120)
    assert at(180) <= best.end <= at(204)


def test_two_separate_peaks_give_two_ranges(make_grid):
    grid = make_grid()
    peaks = categorical(
        "x", "question", grid.asc_sign, {"aries": 50.0, "libra": 50.0}, default=1.0, max_ratio=50
    )
    ranges = infer(grid, [peaks], floor=0).credible_ranges(0.8)
    assert [r.start for r in ranges] == [at(0), at(6 * 30 * 4)]
    # Both peaks are tied, so both are kept whole even though less would reach 80 %.
    assert [r.end for r in ranges] == [at(29 * 4), at((6 * 30 + 29) * 4)]
    assert sum(r.p for r in ranges) == pytest.approx(60 * 50 / (60 * 50 + 300))


def test_flat_posterior_gives_the_whole_window(make_grid):
    grid = make_grid()
    (whole,) = infer(grid).credible_ranges(0.8)
    assert (whole.start, whole.end) == (grid.start_utc, grid.end_utc)
    assert whole.p == pytest.approx(1.0)


def test_entropy_drops_as_evidence_arrives(make_grid):
    grid = make_grid()
    uniform = infer(grid)
    assert uniform.entropy_bits() == pytest.approx(math.log2(grid.n))
    answer = categorical("q", "question", grid.asc_sign, FAVOUR_VIRGO, default=1.0)
    assert infer(grid, [answer]).entropy_bits() < uniform.entropy_bits()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"loglik": np.array([0.0, np.nan])}, "NaN"),
        ({"loglik": np.array([-np.inf, -np.inf])}, "at least one"),
        ({"loglik": np.zeros(2), "weight": -1.0}, "weight"),
        ({"loglik": np.zeros(2), "max_ratio": 0.5}, "max_ratio"),
        ({"loglik": np.zeros((2, 2))}, "one-dimensional"),
    ],
)
def test_evidence_rejects_bad_values(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Evidence(key="x", kind="question", **kwargs)


def test_builders_and_infer_reject_bad_input(make_grid):
    grid = make_grid()
    with pytest.raises(KeyError):
        categorical("q", "question", grid.asc_sign, {"virgo": 2.0})
    with pytest.raises(ValueError, match="> 0"):
        categorical("q", "question", grid.asc_sign, {"virgo": 0.0}, default=1.0)
    with pytest.raises(ValueError, match="start, an end"):
        soft_interval("x", "anchor", grid)
    with pytest.raises(ValueError, match="timezone-aware"):
        soft_interval("x", "anchor", grid, start=datetime(2024, 1, 1))
    with pytest.raises(ValueError, match="end after"):
        soft_interval("x", "anchor", grid, start=at(10), end=at(5))
    with pytest.raises(ValueError, match="one value per slice"):
        infer(grid, [Evidence(key="x", kind="anchor", loglik=np.zeros(3))])
    with pytest.raises(ValueError, match="floor"):
        infer(grid, floor=1.0)
    with pytest.raises(ValueError, match="prior"):
        infer(grid, prior=np.zeros(grid.n))
    with pytest.raises(ValueError, match="mass"):
        infer(grid).credible_ranges(0.0)
