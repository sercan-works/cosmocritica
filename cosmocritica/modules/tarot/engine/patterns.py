"""What a spread says as a whole: a few signals read from the cards together.

Each signal is a key with its own text in the knowledge base (``pattern:<key>``).
Single-card draws have no patterns. Thresholds grow with the spread, so two Cups in
three cards stand out while ten cards need four.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .deck import PIP_RANKS, SUITS, card

MIN_CARDS = 3

MAJORS_MANY = "majors:many"
MAJORS_NONE = "majors:none"
COURT_MANY = "court:many"
REVERSED_MANY = "reversed:many"


def suit_pattern(suit: str) -> str:
    return f"suit:{suit}"


def rank_pattern(rank: int) -> str:
    return f"rank:{rank:02d}"


#: Every pattern key, in the order a reading lists them.
ALL_PATTERNS: tuple[str, ...] = (
    MAJORS_MANY,
    MAJORS_NONE,
    *(suit_pattern(s) for s in SUITS),
    COURT_MANY,
    *(rank_pattern(r) for r in PIP_RANKS),
    REVERSED_MANY,
)


@dataclass(frozen=True)
class Counts:
    total: int
    majors: int
    court: int
    reversed: int
    suits: dict[str, int]
    ranks: dict[int, int]


def counts(cards: Sequence[tuple[str, bool]]) -> Counts:
    """``cards`` is ``[(card key, reversed), …]``."""
    drawn = [(card(key), rev) for key, rev in cards]
    suits = Counter(c.suit for c, _rev in drawn if not c.is_major)
    ranks = Counter(c.number for c, _rev in drawn if c.is_pip)
    return Counts(
        total=len(drawn),
        majors=sum(c.is_major for c, _rev in drawn),
        court=sum(c.is_court for c, _rev in drawn),
        reversed=sum(rev for _c, rev in drawn),
        suits={s: suits.get(s, 0) for s in SUITS},
        ranks=dict(ranks),
    )


def spread_patterns(cards: Sequence[tuple[str, bool]]) -> list[str]:
    c = counts(cards)
    n = c.total
    if n < MIN_CARDS:
        return []
    found = []
    if c.majors * 2 >= n:
        found.append(MAJORS_MANY)
    elif c.majors == 0 and n >= 5:
        found.append(MAJORS_NONE)
    top = max(c.suits.values())
    leaders = [s for s, k in c.suits.items() if k == top]
    if len(leaders) == 1 and top >= max(2, math.ceil(n * 0.4)):
        found.append(suit_pattern(leaders[0]))
    if c.court >= max(2, math.ceil(n * 0.3)):
        found.append(COURT_MANY)
    repeat = 2 if n <= 5 else 3
    found += [rank_pattern(r) for r in sorted(c.ranks) if c.ranks[r] >= repeat]
    if c.reversed * 5 >= n * 3:
        found.append(REVERSED_MANY)
    return found
