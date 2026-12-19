"""The 78-card deck: language-neutral keys and the facts readings are built on.

Keys never change (they are stored in charts and knowledge-base rows):

* Major Arcana: ``major-00`` … ``major-21`` in the 1909 Smith–Waite order (Strength 8, Justice 11).
* Minor Arcana: ``<suit>-01`` … ``<suit>-14`` — 01 is the Ace, 02–10 the pips,
  11 Page, 12 Knight, 13 Queen, 14 King.

Astrological correspondences follow the Golden Dawn attributions (planet, sign or
element per major card) and use the astrology module's keys (``sign:aries``,
``planet:mercury``, ``element:air``) so the two modules can link to each other.
"""

from __future__ import annotations

from dataclasses import dataclass

MAJOR, MINOR = "major", "minor"
SUITS = ("wands", "cups", "swords", "pentacles")
SUIT_ELEMENT = {"wands": "fire", "cups": "water", "swords": "air", "pentacles": "earth"}
ELEMENTS = ("fire", "water", "air", "earth")
ACE, PAGE, KNIGHT, QUEEN, KING = 1, 11, 12, 13, 14
COURT_RANKS = (PAGE, KNIGHT, QUEEN, KING)
PIP_RANKS = tuple(range(1, 11))

SIGN_ELEMENT = {
    "aries": "fire",
    "taurus": "earth",
    "gemini": "air",
    "cancer": "water",
    "leo": "fire",
    "virgo": "earth",
    "libra": "air",
    "scorpio": "water",
    "sagittarius": "fire",
    "capricorn": "earth",
    "aquarius": "air",
    "pisces": "water",
}

#: Major card number → (name key, Golden Dawn correspondence).
MAJOR_ARCANA: tuple[tuple[str, str], ...] = (
    ("fool", "element:air"),
    ("magician", "planet:mercury"),
    ("high_priestess", "planet:moon"),
    ("empress", "planet:venus"),
    ("emperor", "sign:aries"),
    ("hierophant", "sign:taurus"),
    ("lovers", "sign:gemini"),
    ("chariot", "sign:cancer"),
    ("strength", "sign:leo"),
    ("hermit", "sign:virgo"),
    ("wheel_of_fortune", "planet:jupiter"),
    ("justice", "sign:libra"),
    ("hanged_man", "element:water"),
    ("death", "sign:scorpio"),
    ("temperance", "sign:sagittarius"),
    ("devil", "sign:capricorn"),
    ("tower", "planet:mars"),
    ("star", "sign:aquarius"),
    ("moon", "sign:pisces"),
    ("sun", "planet:sun"),
    ("judgement", "element:fire"),
    ("world", "planet:saturn"),
)


@dataclass(frozen=True)
class Card:
    key: str
    arcana: str
    #: Major: 0–21. Minor: 1–14 (Ace … King).
    number: int
    suit: str = ""
    #: Major: from its sign or element (planet cards have none). Minor: the suit's element.
    element: str = ""
    #: ``sign:<key>``, ``planet:<key>`` or ``element:<key>``; major cards only.
    astro: str = ""
    #: Position in the full deck, 0–77 (majors first, then wands, cups, swords, pentacles).
    order: int = 0
    #: Majors only: the language-neutral name key (``fool``, ``magician`` …).
    name: str = ""

    @property
    def is_major(self) -> bool:
        return self.arcana == MAJOR

    @property
    def is_court(self) -> bool:
        return self.arcana == MINOR and self.number in COURT_RANKS

    @property
    def is_pip(self) -> bool:
        return self.arcana == MINOR and self.number in PIP_RANKS


def major_key(number: int) -> str:
    return f"major-{number:02d}"


def minor_key(suit: str, rank: int) -> str:
    return f"{suit}-{rank:02d}"


def _element_of(astro: str) -> str:
    kind, _sep, value = astro.partition(":")
    if kind == "element":
        return value
    if kind == "sign":
        return SIGN_ELEMENT[value]
    return ""


def _build() -> tuple[Card, ...]:
    cards = [
        Card(major_key(n), MAJOR, n, element=_element_of(astro), astro=astro, order=n, name=name)
        for n, (name, astro) in enumerate(MAJOR_ARCANA)
    ]
    for suit in SUITS:
        for rank in range(1, 15):
            cards.append(
                Card(
                    minor_key(suit, rank),
                    MINOR,
                    rank,
                    suit=suit,
                    element=SUIT_ELEMENT[suit],
                    order=len(cards),
                )
            )
    return tuple(cards)


DECK: tuple[Card, ...] = _build()
CARDS: dict[str, Card] = {card.key: card for card in DECK}
CARD_KEYS: tuple[str, ...] = tuple(CARDS)


def card(key: str) -> Card:
    return CARDS[key]
