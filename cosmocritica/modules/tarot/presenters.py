"""What a reading page shows: the drawn cards with their texts, the spread and its patterns.

Two queries: the texts (``TarotText``) and the cards (``TarotCard``). Drafts stay in the
admin; texts under review are shown with a note, like the other readings.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.translation import gettext as _

from cosmocritica.kb.models import KBStatus

from . import kb_keys as K
from . import labels as L
from .engine import CARDS, counts, spread
from .models import TarotCard, TarotText


@dataclass(frozen=True)
class Text:
    keynote: str
    summary: str
    in_review: bool = False


@dataclass(frozen=True)
class DrawnCard:
    index: int
    position: str
    position_name: str
    position_text: Text | None
    crossing: bool
    key: str
    name: str
    numeral: str
    suit: str
    arcana: str
    reversed: bool
    text: Text | None
    keywords: tuple[str, ...]
    #: The card's own page (once its text is out of draft, like the reading texts).
    url: str = ""

    @property
    def image(self) -> str:
        """Static path of the card's face (``tools/fetch_tarot_images.py``)."""
        return f"img/tarot/{self.key}.webp"

    @property
    def orientation_name(self) -> str:
        return L.label(L.ORIENTATIONS, L.REVERSED if self.reversed else L.UPRIGHT)


@dataclass(frozen=True)
class Pattern:
    key: str
    title: str
    text: Text | None


def load_texts(keys: set[str]) -> dict[str, Text]:
    rows = (
        TarotText.objects.filter(key__in=keys)
        .exclude(status=KBStatus.DRAFT)
        .only("key", "keynote", "summary", "status")
    )
    return {
        row.key: Text(row.keynote, row.summary, row.status == KBStatus.REVIEW)
        for row in rows
        if row.keynote or row.summary
    }


def load_cards(keys: set[str]) -> dict[str, TarotCard]:
    return {c.key: c for c in TarotCard.objects.filter(key__in=keys)}


def _keywords(row: TarotCard | None, reversed_: bool) -> tuple[str, ...]:
    if row is None or row.status == KBStatus.DRAFT:
        return ()
    return tuple(row.reversed_keyword_list if reversed_ else row.upright_keyword_list)


def reading_context(chart, *, is_own: bool) -> dict:
    result = chart.result
    spread_key, topic = result["spread"], result.get("topic", L.GENERAL)
    layout = spread(spread_key)
    crossing = {p.key for p in layout.positions if p.crossing}
    drawn = result["cards"]
    orientation = {True: L.REVERSED, False: L.UPRIGHT}
    keys = {K.spread_key(spread_key)}
    keys |= {K.position_key(spread_key, d["position"]) for d in drawn}
    keys |= {K.reading_key(d["card"], topic, orientation[d["reversed"]]) for d in drawn}
    keys |= {K.pattern_key(p) for p in result.get("patterns", [])}
    texts = load_texts(keys)
    rows = load_cards({d["card"] for d in drawn})

    cards = []
    for index, d in enumerate(drawn, start=1):
        key, reversed_ = d["card"], d["reversed"]
        facts, row = CARDS[key], rows.get(key)
        cards.append(
            DrawnCard(
                index=index,
                position=d["position"],
                position_name=L.position_name(spread_key, d["position"]),
                position_text=texts.get(K.position_key(spread_key, d["position"])),
                crossing=d["position"] in crossing,
                key=key,
                name=L.card_name(key),
                numeral=L.card_numeral(key),
                suit=facts.suit,
                arcana=facts.arcana,
                reversed=reversed_,
                text=texts.get(K.reading_key(key, topic, orientation[reversed_])),
                keywords=_keywords(row, reversed_),
                url=row.get_absolute_url() if row and row.status != KBStatus.DRAFT else "",
            )
        )
    patterns = [
        Pattern(p, L.pattern_title(p), texts.get(K.pattern_key(p))) for p in result.get("patterns", [])
    ]
    tally = counts([(d["card"], d["reversed"]) for d in drawn])
    return {
        "spread_key": spread_key,
        "spread_name": L.label(L.SPREADS, spread_key),
        "spread_text": texts.get(K.spread_key(spread_key)),
        "topic": topic,
        "topic_name": L.label(L.TOPICS, topic),
        # The question is the asker's own: a shared link does not show it.
        "question": result.get("question", "") if is_own else "",
        "cards": cards,
        "patterns": patterns,
        "tally": _tally(tally),
        "in_review": any(t.in_review for t in texts.values()),
    }


def _tally(tally) -> list[str]:
    """Short facts for a spread of three or more cards ("2 Büyük Arkana", "1 ters")."""
    if tally.total < 3:
        return []
    facts = [_("%(n)s Büyük Arkana") % {"n": tally.majors}]
    facts += [f"{n} {L.SUIT_NAMES[s]}" for s, n in tally.suits.items() if n]
    if tally.reversed:
        facts.append(_("%(n)s ters") % {"n": tally.reversed})
    return facts
