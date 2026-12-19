"""Keys of the tarot texts. Built from the engine, so every key a reading looks up exists.

* ``TarotCard.key`` is the engine's card key (``major-00``, ``cups-14``).
* ``TarotText.key``:

  - ``reading:<card>:<topic>:<orientation>`` — the card in a reading (468 rows)
  - ``spread:<spread>`` — what a spread is for
  - ``position:<spread>:<position>`` — what a place in the spread asks
  - ``pattern:<pattern>`` — a signal of the spread as a whole (``pattern:suit:cups``)
"""

from __future__ import annotations

from .engine import ALL_PATTERNS, CARD_KEYS, SPREADS
from .labels import ORIENTATIONS, TOPICS

READING, SPREAD, POSITION, PATTERN = "reading", "spread", "position", "pattern"


def reading_key(card: str, topic: str, orientation: str) -> str:
    return f"{READING}:{card}:{topic}:{orientation}"


def spread_key(spread: str) -> str:
    return f"{SPREAD}:{spread}"


def position_key(spread: str, position: str) -> str:
    return f"{POSITION}:{spread}:{position}"


def pattern_key(pattern: str) -> str:
    return f"{PATTERN}:{pattern}"


def card_keys() -> list[str]:
    return list(CARD_KEYS)


def text_keys() -> list[str]:
    """Every ``TarotText`` key in display order."""
    keys = [reading_key(c, t, o) for c in CARD_KEYS for t in TOPICS for o in ORIENTATIONS]
    keys += [spread_key(s) for s in SPREADS]
    keys += [position_key(s, p.key) for s, layout in SPREADS.items() for p in layout.positions]
    keys += [pattern_key(p) for p in ALL_PATTERNS]
    return keys
