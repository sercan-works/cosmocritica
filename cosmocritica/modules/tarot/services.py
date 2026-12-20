"""Tarot readings on top of the platform's charts.

A reading is a :class:`charts.Chart` without people. ``Chart.result`` keeps what was
drawn (cards, positions, orientation), the topic and the question; the texts are read
from the knowledge base when the page is shown, so an editor's corrections reach old
readings too. A draw is an event, not a calculation: it is never recomputed.

The card of the day is drawn once per owner and day; asking again opens the same reading.
"""

from __future__ import annotations

from datetime import date

from django.utils import timezone
from django.utils.formats import date_format

from cosmocritica.charts.models import Chart
from cosmocritica.charts.services import begin_chart, get_kind, save_chart

from . import labels as L
from .engine import ENGINE_VERSION, draw, spread_patterns
from .engine.draw import valid_picks
from .engine.spreads import DAILY

MODULE = "tarot"


def today() -> date:
    return timezone.localdate()


def todays_daily(request) -> Chart | None:
    """Today's card of this browser or account, if drawn (creates no identity)."""
    day = today().isoformat()
    return (
        Chart.objects.owned_by(request)
        .filter(module=MODULE, kind=DAILY, input_hash=day)
        .order_by("created_at")
        .first()
    )


def reading_title(kind: str, topic: str, day: date) -> str:
    detail = date_format(day, "j F Y") if kind == DAILY else L.label(L.TOPICS, topic)
    return f"{L.label(L.SPREADS, kind)} · {detail}"


def create_reading(request, kind: str, *, topic: str, question: str, reversals: bool, picks) -> Chart:
    """Draw and save a reading (policy → draw → save). The card of the day is reused for the day."""
    get_kind(MODULE, kind)
    day = today()
    if kind == DAILY:
        existing = todays_daily(request)
        if existing is not None:
            return existing
        topic, question = L.GENERAL, ""
    owner = begin_chart(request, MODULE, kind)
    drawn = draw(kind, picks=picks, reversals=reversals)
    result = {
        "spread": kind,
        "topic": topic,
        "question": question,
        "reversals": reversals,
        "picked": valid_picks(picks, len(drawn)) is not None,
        "cards": [d.as_dict() for d in drawn],
        "patterns": spread_patterns([(d.card, d.reversed) for d in drawn]),
        "drawn_on": day.isoformat(),
    }
    return save_chart(
        request,
        owner,
        module=MODULE,
        kind=kind,
        title=reading_title(kind, topic, day),
        members=[],
        options={"topic": topic, "reversals": reversals},
        result=result,
        engine_version=ENGINE_VERSION,
        input_hash=day.isoformat() if kind == DAILY else "",
    )
