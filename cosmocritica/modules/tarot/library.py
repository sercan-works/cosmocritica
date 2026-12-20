"""The card library: ``/tarot/kartlar/`` (78 cards by arcana and suit) and one page per card.

Every card answers 200. A card whose text is not yet published carries a note and
``noindex``; only published cards are in the sitemap. Drafts show their structure only.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.urls import reverse
from django.utils.translation import gettext as _

from cosmocritica.charts.presenters import Attr
from cosmocritica.kb.models import KBStatus

from . import kb_keys as K
from . import labels as L
from .engine import CARD_KEYS, CARDS
from .engine.deck import MAJOR, SUITS
from .models import TarotCard, TarotText, TextKind
from .presenters import Text

#: Anchor of each group on the list page (``#buyuk-arkana``, ``#kupalar``).
MAJOR_ANCHOR = "buyuk-arkana"
SUIT_ANCHORS = {"wands": "asalar", "cups": "kupalar", "swords": "kiliclar", "pentacles": "tilsimlar"}


def card_url(key: str) -> str:
    """A card's page, from its engine key (slugs are permanent, so no query)."""
    return reverse("tarot:card", args=[L.card_slug(key)])


def group_anchor(card: TarotCard) -> str:
    return MAJOR_ANCHOR if card.arcana == MAJOR else SUIT_ANCHORS[card.suit]


def group_title(card: TarotCard) -> str:
    return L.label(L.ARCANA, MAJOR) if card.arcana == MAJOR else L.label(L.SUITS, card.suit)


@dataclass
class Group:
    anchor: str
    title: str
    note: str = ""
    cards: list[TarotCard] = field(default_factory=list)


def groups() -> list[Group]:
    """The deck for the list page, in one query."""
    out = {
        MAJOR: Group(MAJOR_ANCHOR, L.label(L.ARCANA, MAJOR), _("Hayatın büyük dersleri ve dönüm noktaları"))
    }
    for suit in SUITS:
        element = L.label(L.ELEMENTS, CARDS[f"{suit}-01"].element)
        out[suit] = Group(SUIT_ANCHORS[suit], L.label(L.SUITS, suit), _("Element: %(e)s") % {"e": element})
    for card in TarotCard.objects.order_by("order"):
        out[MAJOR if card.arcana == MAJOR else card.suit].cards.append(card)
    return list(out.values())


@dataclass(frozen=True)
class TopicReading:
    topic: str
    title: str
    upright: Text | None
    reversed: Text | None


def _facts(card: TarotCard) -> list[Attr]:
    list_url = reverse("tarot:cards")
    facts = [Attr(_("Arkana"), L.label(L.ARCANA, card.arcana), f"{list_url}#{group_anchor(card)}")]
    if card.arcana == MAJOR:
        facts.append(Attr(_("Numara"), L.card_numeral(card.key)))
    else:
        facts.append(Attr(_("Takım"), L.label(L.SUITS, card.suit), f"{list_url}#{group_anchor(card)}"))
    if card.element:
        facts.append(Attr(_("Element"), L.label(L.ELEMENTS, card.element)))
    if card.astro:
        facts.append(Attr(_("Astrolojik karşılık"), L.astro_label(card.astro)))
    return facts


def _readings(card: TarotCard) -> list[TopicReading]:
    rows = (
        TarotText.objects.filter(kind=TextKind.READING, card=card.key)
        .exclude(status=KBStatus.DRAFT)
        .only("key", "keynote", "summary", "status")
    )
    texts = {r.key: Text(r.keynote, r.summary, r.status == KBStatus.REVIEW) for r in rows if r.summary}
    readings = []
    for topic in L.TOPICS:
        upright = texts.get(K.reading_key(card.key, topic, L.UPRIGHT))
        reversed_ = texts.get(K.reading_key(card.key, topic, L.REVERSED))
        if upright or reversed_:
            readings.append(TopicReading(topic, L.label(L.TOPICS, topic), upright, reversed_))
    return readings


def _neighbour(index: int) -> dict | None:
    if not 0 <= index < len(CARD_KEYS):
        return None
    key = CARD_KEYS[index]
    return {"title": L.card_name(key), "url": card_url(key)}


def card_page(card: TarotCard) -> dict:
    """Context for one card's page (one query for its six readings)."""
    index = CARD_KEYS.index(card.key)
    draft = card.status == KBStatus.DRAFT
    return {
        "entry": card,
        "image": f"img/tarot/{card.key}.webp",
        "eyebrow": " · ".join(
            filter(
                None,
                [L.label(L.ARCANA, card.arcana), L.card_numeral(card.key) or L.label(L.SUITS, card.suit)],
            )
        ),
        "group_title": group_title(card),
        "group_url": f"{reverse('tarot:cards')}#{group_anchor(card)}",
        "facts": _facts(card),
        # A draft's texts stay in the admin; its page shows the structure only.
        "readings": [] if draft else _readings(card),
        "show_text": not draft,
        "is_draft": card.status != KBStatus.PUBLISHED,
        "in_review": card.status == KBStatus.REVIEW,
        "previous": _neighbour(index - 1),
        "next": _neighbour(index + 1),
    }
