"""The questionnaire: which question to ask next, and what an answer is worth.

Each question reads one *feature* of a slice: the rising sign or its element or
modality, the Sun's house (which is the time of day), whether a planet is rising, the
Moon's element. Each option *favours* some values of that feature. ``P(option | value)``
is one for every option plus ``boost`` for the favoured ones, normalised over the
options, so an answer is worth at most ``1 + boost`` to one (2:1 by default). These
are mild on purpose: what a questionnaire can say about the birth time is unproven,
and calibration data will tune (or retire) every question.

The next question is the one expected to shrink the uncertainty about the rising sign
the most (expected information gain over the current posterior). Questions that cannot
tell the remaining slices apart (the Moon's sign on a day it never changes sign, say)
score zero and are never asked.

Keys are language-neutral; the wording lives with the page that asks.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.provider import wrap180

from ..data.signs import ELEMENT, MODALITY
from .evidence import Evidence, categorical
from .grid import Grid
from .posterior import Posterior

#: Stop when the leading rising sign reaches this share…
TARGET_SHARE = 0.70
#: …or after this many answered questions…
MAX_QUESTIONS = 12
#: …or when no question is expected to teach more than this (bits).
MIN_GAIN_BITS = 0.01
#: A planet within this many degrees of the Ascendant counts as rising.
RISING_ORB = 8.0
#: The option key for "I don't know": no evidence, and the question is not asked again.
SKIP = "skip"

RISING_BODIES: tuple[Body, ...] = (Body.SATURN, Body.MARS, Body.JUPITER, Body.VENUS, Body.MOON, Body.URANUS)
_EAST = {1, 2, 3, 10, 11, 12}


@dataclass(frozen=True)
class Option:
    key: str
    favours: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        object.__setattr__(self, "favours", frozenset(self.favours))


@dataclass(frozen=True)
class Question:
    key: str
    feature: str
    options: tuple[Option, ...]
    boost: float = 1.0

    def __post_init__(self) -> None:
        keys = [o.key for o in self.options]
        if len(keys) < 2 or len(set(keys)) != len(keys) or SKIP in keys:
            raise ValueError(f"Question {self.key!r} needs two or more distinct option keys (not {SKIP!r}).")

    def option(self, key: str) -> Option:
        for option in self.options:
            if option.key == key:
                return option
        raise KeyError(f"Question {self.key!r} has no option {key!r}.")

    def table(self, values: Iterable[str]) -> dict[str, dict[str, float]]:
        """``P(option | value)`` for each option and each value of the feature."""
        out: dict[str, dict[str, float]] = {o.key: {} for o in self.options}
        for value in values:
            weights = [1.0 + (self.boost if value in o.favours else 0.0) for o in self.options]
            total = sum(weights)
            for option, w in zip(self.options, weights, strict=True):
                out[option.key][value] = w / total
        return out


def _rising(body: Body) -> Question:
    """How well "a planet on the Ascendant" fits: yes / somewhat / no."""
    options = (Option("yes", {"yes"}), Option("some"), Option("no", {"no"}))
    return Question(f"rising_{body.value}", f"rising:{body.value}", options)


ELEMENTS = ("fire", "earth", "air", "water")

BANK: tuple[Question, ...] = (
    # The rising sign: first impression, manner, look (the classical descriptions).
    Question("first_impression", "asc_element", tuple(Option(e, {e}) for e in ELEMENTS)),
    Question("approach", "asc_modality", tuple(Option(m, {m}) for m in ("cardinal", "fixed", "mutable"))),
    Question(
        "gaze",
        "asc_sign",
        (
            Option("intense", {"scorpio", "aries", "capricorn"}),
            Option("soft", {"pisces", "cancer", "libra", "taurus"}),
            Option("lively", {"gemini", "sagittarius", "aquarius", "virgo"}),
            Option("warm", {"leo", "aries", "sagittarius"}),
        ),
    ),
    Question(
        "build",
        "asc_sign",
        (
            Option("slender", {"gemini", "virgo", "sagittarius", "aquarius"}),
            Option("sturdy", {"taurus", "leo", "scorpio", "cancer"}),
            Option("angular", {"aries", "capricorn"}),
            Option("soft", {"libra", "pisces", "cancer"}),
        ),
    ),
    Question(
        "conflict",
        "asc_sign",
        (
            Option("direct", {"aries", "leo", "sagittarius"}),
            Option("mediate", {"libra", "pisces", "gemini"}),
            Option("withdraw", {"scorpio", "taurus", "capricorn", "cancer"}),
            Option("reason", {"aquarius", "virgo", "gemini"}),
        ),
    ),
    Question(
        "childhood",
        "asc_sign",
        (
            Option("restless", {"aries", "gemini", "sagittarius"}),
            Option("calm", {"taurus", "virgo", "cancer"}),
            Option("mature", {"capricorn", "virgo", "scorpio"}),
            Option("dreamy", {"pisces", "cancer", "aquarius"}),
            Option("centre", {"leo", "libra"}),
        ),
    ),
    # The Sun's house: where the Sun stood in the sky, i.e. the time of day.
    Question("outward", "sun_hemisphere", (Option("outward", {"above"}), Option("inward", {"below"}))),
    Question("own_way", "sun_side", (Option("self", {"east"}), Option("others", {"west"}))),
    Question(
        "life_focus",
        "sun_house",
        (
            Option("career", {"9", "10", "11"}),
            Option("relationships", {"6", "7", "8"}),
            Option("home", {"3", "4", "5"}),
            Option("self", {"12", "1", "2"}),
        ),
    ),
    Question("solitude", "sun_house", (Option("yes", {"12", "4", "8"}), Option("no"))),
    # Planets on the Ascendant.
    *(_rising(body) for body in RISING_BODIES),
    # The Moon's sign, when it changes that day.
    Question("feelings", "moon_element", tuple(Option(e, {e}) for e in ELEMENTS)),
)

BANK_BY_KEY: dict[str, Question] = {q.key: q for q in BANK}


def features(grid: Grid) -> dict[str, np.ndarray]:
    """Every feature a question can read, per slice (string categories)."""
    asc = grid.asc_sign
    out = {
        "asc_sign": asc,
        "asc_element": np.array([ELEMENT[s] for s in asc.tolist()]),
        "asc_modality": np.array([MODALITY[s] for s in asc.tolist()]),
    }
    if grid.houses:
        sun = grid.house(Body.SUN)
        out["sun_house"] = sun.astype(str)
        out["sun_hemisphere"] = np.where(sun >= 7, "above", "below")
        out["sun_side"] = np.where(np.isin(sun, list(_EAST)), "east", "west")
    if grid.lons:
        for body in RISING_BODIES:
            close = np.abs(wrap180(grid.lons[body] - grid.asc)) <= RISING_ORB
            out[f"rising:{body.value}"] = np.where(close, "yes", "no")
        out["moon_element"] = np.array([ELEMENT[s] for s in grid.sign(Body.MOON).tolist()])
    return out


def _likelihoods(question: Question, values: np.ndarray) -> np.ndarray:
    """``P(option | slice)``: one row per slice, one column per option."""
    table = question.table(np.unique(values).tolist())
    return np.stack([np.vectorize(table[o.key].__getitem__)(values) for o in question.options], axis=1)


def answer_evidence(question: Question, option_key: str, grid: Grid, feats: dict | None = None) -> Evidence:
    question.option(option_key)  # unknown option → KeyError
    values = (feats or features(grid))[question.feature]
    table = question.table(np.unique(values).tolist())
    return categorical(
        f"q:{question.key}",
        "question",
        values,
        table[option_key],
        meta={"question": question.key, "option": option_key},
    )


def _entropy(p: np.ndarray) -> float:
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def _sign_entropy(probs: np.ndarray, sign_index: np.ndarray, n_signs: int) -> float:
    return _entropy(np.bincount(sign_index, weights=probs, minlength=n_signs))


def expected_gain(question: Question, posterior: Posterior, feats: dict | None = None) -> float:
    """Bits of rising-sign uncertainty this question is expected to remove."""
    grid = posterior.grid
    values = (feats or features(grid)).get(question.feature)
    if values is None or len(np.unique(values)) < 2:
        return 0.0
    signs, sign_index = np.unique(grid.asc_sign, return_inverse=True)
    probs = posterior.probs
    before = _sign_entropy(probs, sign_index, len(signs))
    lik = _likelihoods(question, values)
    after = 0.0
    for j in range(lik.shape[1]):
        joint = probs * lik[:, j]
        p_option = joint.sum()
        if p_option > 0:
            after += p_option * _sign_entropy(joint / p_option, sign_index, len(signs))
    return max(before - after, 0.0)


@dataclass(frozen=True)
class Pick:
    question: Question | None
    gain: float
    #: Why the questionnaire ended (``None`` while there is a question to ask).
    stop: str | None


def next_question(
    posterior: Posterior,
    asked: Sequence[str],
    *,
    answered: int,
    bank: Sequence[Question] = BANK,
    feats: dict | None = None,
) -> Pick:
    """The most informative question not asked yet, or why to stop."""
    shares = posterior.sign_shares()
    if shares and next(iter(shares.values())) >= TARGET_SHARE:
        return Pick(None, 0.0, "confident")
    if answered >= MAX_QUESTIONS:
        return Pick(None, 0.0, "enough")
    feats = feats or features(posterior.grid)
    done = set(asked)
    best, best_gain = None, 0.0
    for question in bank:
        if question.key in done:
            continue
        gain = expected_gain(question, posterior, feats)
        if gain > best_gain + 1e-12:
            best, best_gain = question, gain
    if best is None or best_gain < MIN_GAIN_BITS:
        return Pick(None, best_gain, "exhausted")
    return Pick(best, best_gain, None)
