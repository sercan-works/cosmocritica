"""Pure tarot engine: deck, spreads, drawing and spread patterns. Imports nothing from Django."""

from .deck import CARD_KEYS, CARDS, DECK, Card, card
from .draw import DrawnCard, draw
from .patterns import ALL_PATTERNS, counts, spread_patterns
from .spreads import SPREADS, Spread, spread

#: Stored on every reading (``Chart.engine_version``). Bump MINOR when a draw's stored
#: shape changes, MAJOR when old readings can no longer be shown.
ENGINE_VERSION = "1.0.0"

__all__ = [
    "ALL_PATTERNS",
    "CARDS",
    "CARD_KEYS",
    "DECK",
    "ENGINE_VERSION",
    "SPREADS",
    "Card",
    "DrawnCard",
    "Spread",
    "card",
    "counts",
    "draw",
    "spread",
    "spread_patterns",
]
