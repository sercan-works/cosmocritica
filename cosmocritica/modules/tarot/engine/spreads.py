"""Spreads and their positions. Keys are stored in charts and never change.

Layout lives in CSS (``tarot.css``, one class per position): the site's CSP allows
no inline styles, and the arrangement is a presentation detail anyway. ``crossing``
marks the Celtic Cross card that lies across the first one.
"""

from __future__ import annotations

from dataclasses import dataclass

DAILY, THREE, CELTIC, RELATIONSHIP = "daily", "three", "celtic", "relationship"


@dataclass(frozen=True)
class Position:
    key: str
    crossing: bool = False


@dataclass(frozen=True)
class Spread:
    key: str
    positions: tuple[Position, ...]

    @property
    def size(self) -> int:
        return len(self.positions)

    @property
    def position_keys(self) -> tuple[str, ...]:
        return tuple(p.key for p in self.positions)


def _spread(key: str, *positions: str | Position) -> Spread:
    return Spread(key, tuple(p if isinstance(p, Position) else Position(p) for p in positions))


SPREADS: dict[str, Spread] = {
    s.key: s
    for s in (
        _spread(DAILY, "card"),
        _spread(THREE, "past", "present", "future"),
        _spread(
            CELTIC,
            "present",
            Position("challenge", crossing=True),
            "foundation",
            "past",
            "crown",
            "near_future",
            "self",
            "environment",
            "hopes_fears",
            "outcome",
        ),
        _spread(RELATIONSHIP, "you", "partner", "bond", "challenge", "potential"),
    )
}


def spread(key: str) -> Spread:
    return SPREADS[key]
