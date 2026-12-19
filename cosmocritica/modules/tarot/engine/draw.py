"""Drawing cards for a spread.

The server shuffles the whole deck at the moment of the request. On the page the
visitor picks face-down cards from a fan; their positions in the fan (``picks``)
index into this shuffle, so the choice is theirs while the randomness stays on the
server. Without JavaScript (or with unusable picks) the top cards are dealt.
"""

from __future__ import annotations

import random
import secrets
from collections.abc import Sequence
from dataclasses import dataclass

from .deck import CARD_KEYS
from .spreads import spread

#: Chance that a card comes up reversed when reversals are on (a shuffled deck where
#: half the cards were turned around).
REVERSAL_PROBABILITY = 0.5
DECK_SIZE = len(CARD_KEYS)


@dataclass(frozen=True)
class DrawnCard:
    position: str
    card: str
    reversed: bool

    def as_dict(self) -> dict:
        return {"position": self.position, "card": self.card, "reversed": self.reversed}


def valid_picks(picks: Sequence[int] | None, count: int) -> list[int] | None:
    """``picks`` when they are ``count`` distinct fan positions inside the deck, else None."""
    if picks is None or len(picks) != count or len(set(picks)) != count:
        return None
    if not all(isinstance(p, int) and 0 <= p < DECK_SIZE for p in picks):
        return None
    return list(picks)


def draw(
    spread_key: str,
    *,
    picks: Sequence[int] | None = None,
    reversals: bool = True,
    rng: random.Random | None = None,
) -> list[DrawnCard]:
    layout = spread(spread_key)
    rng = rng or secrets.SystemRandom()
    deck = list(CARD_KEYS)
    rng.shuffle(deck)
    indices = valid_picks(picks, layout.size) or list(range(layout.size))
    return [
        DrawnCard(position.key, deck[index], reversals and rng.random() < REVERSAL_PROBABILITY)
        for position, index in zip(layout.positions, indices, strict=True)
    ]
