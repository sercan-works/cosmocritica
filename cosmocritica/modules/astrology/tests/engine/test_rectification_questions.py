from datetime import UTC, datetime

import numpy as np
import pytest

from cosmocritica.modules.astrology.engine.data.signs import ELEMENT, SIGNS
from cosmocritica.modules.astrology.engine.rectification import (
    BANK,
    BANK_BY_KEY,
    MAX_QUESTIONS,
    SKIP,
    TARGET_SHARE,
    Option,
    Question,
    answer_evidence,
    build_grid,
    expected_gain,
    features,
    infer,
    next_question,
)

ISTANBUL = (41.0082, 28.9784)


def test_every_question_has_wording_keys_and_a_known_feature(provider):
    grid = build_grid(
        provider,
        datetime(1995, 6, 14, 21, tzinfo=UTC),
        datetime(1995, 6, 15, 21, tzinfo=UTC),
        *ISTANBUL,
        house_system="placidus",
    )
    feats = features(grid)
    for question in BANK:
        assert question.feature in feats, question.key
    assert len(BANK_BY_KEY) == len(BANK)


def test_table_rows_are_probabilities_and_favoured_options_get_the_boost():
    q = Question("q", "f", (Option("a", {"x"}), Option("b", {"y"}), Option("c")), boost=1.0)
    table = q.table(["x", "y", "z"])
    for value in ("x", "y", "z"):
        assert sum(table[o][value] for o in ("a", "b", "c")) == pytest.approx(1.0)
    assert table["a"]["x"] / table["b"]["x"] == pytest.approx(2.0)
    assert table["a"]["z"] == table["b"]["z"] == table["c"]["z"]


@pytest.mark.parametrize(
    "options",
    [
        (Option("a"),),
        (Option("a"), Option("a")),
        (Option("a"), Option(SKIP)),
    ],
)
def test_question_needs_distinct_options(options):
    with pytest.raises(ValueError, match="distinct option keys"):
        Question("bad", "f", options)


def test_unknown_option_is_an_error(make_grid):
    q = BANK_BY_KEY["first_impression"]
    with pytest.raises(KeyError):
        q.option("nope")
    with pytest.raises(KeyError):
        answer_evidence(q, "nope", make_grid())


def test_features_of_a_grid_without_planets_are_the_rising_sign_only(make_grid):
    grid = make_grid()
    feats = features(grid)
    assert set(feats) == {"asc_sign", "asc_element", "asc_modality"}
    assert [ELEMENT[s] for s in feats["asc_sign"].tolist()] == feats["asc_element"].tolist()


def test_features_of_a_real_day(provider):
    grid = build_grid(
        provider,
        datetime(1995, 6, 14, 21, tzinfo=UTC),
        datetime(1995, 6, 15, 21, tzinfo=UTC),
        *ISTANBUL,
        house_system="placidus",
    )
    feats = features(grid)
    # The Sun goes once round the houses in a day.
    assert set(feats["sun_house"].tolist()) == {str(h) for h in range(1, 13)}
    assert set(feats["sun_hemisphere"].tolist()) == {"above", "below"}
    # Local noon (≈ 13:00 summer time, 10:00 UTC): Sun high, in the 9th or 10th house.
    noon = int(
        np.argmin(
            [abs((t - datetime(1995, 6, 15, 10, 10, tzinfo=UTC)).total_seconds()) for t in grid.times_utc]
        )
    )
    assert feats["sun_house"][noon] in {"9", "10"}
    assert feats["sun_hemisphere"][noon] == "above"


def test_gain_is_zero_for_a_feature_the_grid_lacks_or_never_changes(make_grid):
    grid = make_grid()
    posterior = infer(grid)
    assert expected_gain(BANK_BY_KEY["life_focus"], posterior) == 0.0
    one_sign = make_grid(counts=[40] + [0] * 11)
    assert expected_gain(BANK_BY_KEY["first_impression"], infer(one_sign)) == 0.0


def test_gain_is_positive_and_below_the_entropy(make_grid):
    posterior = infer(make_grid())
    for key in ("first_impression", "approach", "conflict", "childhood"):
        gain = expected_gain(BANK_BY_KEY[key], posterior)
        assert 0.0 < gain < posterior.entropy_bits()
    # A twelve-way sign question beats a two-way modality split… at least the element one.
    assert expected_gain(BANK_BY_KEY["first_impression"], posterior) > 0.05


def test_answer_evidence_favours_the_matching_slices(make_grid):
    grid = make_grid()
    ev = answer_evidence(BANK_BY_KEY["first_impression"], "fire", grid)
    assert ev.key == "q:first_impression"
    assert ev.kind == "question"
    assert ev.meta == {"question": "first_impression", "option": "fire"}
    fire = np.isin(grid.asc_sign, ["aries", "leo", "sagittarius"])
    assert ev.loglik[fire].min() > ev.loglik[~fire].max()
    # 2:1 at most.
    assert ev.loglik[fire].max() - ev.loglik[~fire].min() == pytest.approx(np.log(2.0))


def test_next_question_skips_what_was_asked(make_grid):
    posterior = infer(make_grid())
    first = next_question(posterior, [], answered=0)
    assert first.question is not None
    assert first.stop is None
    second = next_question(posterior, [first.question.key], answered=1)
    assert second.question is not None
    assert second.question.key != first.question.key


def test_next_question_stops_when_confident(make_grid):
    grid = make_grid(counts=[400] + [1] * 11)
    posterior = infer(grid)
    assert next(iter(posterior.sign_shares().values())) >= TARGET_SHARE
    pick = next_question(posterior, [], answered=0)
    assert (pick.question, pick.stop) == (None, "confident")


def test_next_question_stops_after_enough_answers(make_grid):
    pick = next_question(infer(make_grid()), [], answered=MAX_QUESTIONS)
    assert (pick.question, pick.stop) == (None, "enough")


def test_next_question_stops_when_nothing_is_left_to_learn(make_grid):
    posterior = infer(make_grid())
    asked = [q.key for q in BANK if q.feature.startswith("asc_")]
    pick = next_question(posterior, asked, answered=len(asked))
    # Only time-of-day and planet questions remain, and this grid has neither.
    assert (pick.question, pick.stop) == (None, "exhausted")


def test_consistent_answers_find_the_rising_sign(make_grid):
    grid = make_grid()
    truth = "scorpio"
    feats = features(grid)
    true_values = {name: feats[name][grid.asc_sign == truth][0] for name in feats}
    evidence, asked = [], []
    posterior = infer(grid)
    for _ in range(MAX_QUESTIONS):
        pick = next_question(posterior, asked, answered=len(asked), feats=feats)
        if pick.question is None:
            break
        q = pick.question
        value = true_values[q.feature]
        best = max(q.options, key=lambda o: q.table([value])[o.key][value])
        evidence.append(answer_evidence(q, best.key, grid, feats))
        asked.append(q.key)
        posterior = infer(grid, evidence)
    shares = posterior.sign_shares()
    assert next(iter(shares)) == truth
    assert shares[truth] > 2 / len(SIGNS)
