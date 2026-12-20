"""Tarot pages: landing page, the four reading forms, the reading page and the card library.

* valid POST → 302 to ``/harita/<uuid>/`` (works without JavaScript)
* the card of the day is drawn once a day: the form opens today's reading if it exists
* invalid → 422 with the form re-rendered
* access policy denial → 403/429

The AI summary (``ai_summary``) answers a ``fetch`` that accepts ``text/event-stream`` with
server-sent events (``delta`` … then ``done`` or ``error``); a plain form POST waits for
the whole text and redirects back to the reading.
"""

from __future__ import annotations

import json

from django.contrib import messages
from django.http import Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.charts.access import get_owned_chart
from cosmocritica.charts.services import get_kind
from cosmocritica.core.policy import PolicyDenied, denied_response, enforce
from cosmocritica.core.registry import registry
from cosmocritica.kb.models import KBStatus
from cosmocritica.legal.models import ConsentSource, DocumentKind
from cosmocritica.legal.services import record_consent

from . import ai, library, presenters, services
from . import labels as L
from .engine import spread
from .engine.spreads import CELTIC, DAILY, RELATIONSHIP, THREE
from .forms import ReadingForm
from .models import TarotCard

CREATE_TEMPLATE = "tarot/create.html"


def index(request):
    return render(
        request,
        "tarot/index.html",
        {"module": registry.get(services.MODULE), "daily": services.todays_daily(request)},
    )


def _invalid(request, kind: str, context: dict, form):
    fields = sorted(form.errors)
    # Field names only: the question is personal and never goes into the log.
    log_event(
        request,
        EventType.FORM_INVALID,
        object_type=f"{services.MODULE}.{kind}",
        metadata={"fields": fields, **({"bot": form.bot_reason} if form.bot_reason else {})},
        meaningful=False,
    )
    request.activity_logged = True
    return render(request, CREATE_TEMPLATE, context, status=422)


def _create(request, kind: str):
    chart_kind = get_kind(services.MODULE, kind)
    if kind == DAILY and request.method == "GET" and (today := services.todays_daily(request)):
        return redirect(today)
    form = ReadingForm(request.POST or None, spread_key=kind)
    layout = spread(kind)
    context = {
        "chart_kind": chart_kind,
        "form": form,
        "spread_size": layout.size,
        "positions": [L.position_name(kind, key) for key in layout.position_keys],
    }
    if request.method != "POST":
        return render(request, CREATE_TEMPLATE, context)
    if not form.is_valid():
        return _invalid(request, kind, context, form)
    try:
        chart = services.create_reading(request, kind, **form.options)
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return redirect(chart)


# --- card library ------------------------------------------------------------------------


def card_list(request):
    return render(request, "tarot/cards.html", {"groups": library.groups()})


def card_detail(request, slug: str):
    card = get_object_or_404(TarotCard, slug=slug)
    log_event(request, EventType.KB_VIEWED, object_type="tarot.card", object_key=card.key, meaningful=False)
    request.activity_logged = True
    response = render(request, "tarot/card.html", library.card_page(card))
    if card.status != KBStatus.PUBLISHED:
        response["X-Robots-Tag"] = "noindex"
    return response


# --- reading forms -------------------------------------------------------------------------


@require_http_methods(["GET", "POST"])
def daily_create(request):
    return _create(request, DAILY)


@require_http_methods(["GET", "POST"])
def three_create(request):
    return _create(request, THREE)


@require_http_methods(["GET", "POST"])
def celtic_create(request):
    return _create(request, CELTIC)


@require_http_methods(["GET", "POST"])
def relationship_create(request):
    return _create(request, RELATIONSHIP)


def chart_detail(request, chart):
    """Registry hook: render one reading (ownership was checked by the dispatcher)."""
    is_own = getattr(request, "chart_is_own", False)
    context = {
        "chart": chart,
        "is_own": is_own,
        # The owner's first look turns the cards over one by one (the view is counted after this).
        "reveal": is_own and chart.view_count == 0,
        **presenters.reading_context(chart, is_own=is_own),
        **_ai_context(chart, is_own),
    }
    return render(request, "tarot/reading.html", context)


def _ai_context(chart, is_own: bool) -> dict:
    # Only the owner sees the summary: it may echo the question, which a shared link hides.
    if not is_own:
        return {}
    summary = ai.saved(chart)
    available = summary is None and ai.is_available()
    return {
        "ai_summary": summary,
        "ai_available": available,
        "ai_cap_reached": available and ai.cap_reached(),
        "ai_document": ai.consent_document() if available else None,
    }


# --- AI summary --------------------------------------------------------------------------


def _back(chart):
    return redirect(f"{chart.get_absolute_url()}#yorum")


def _ai_error(request, chart, message: str, status: int, streaming: bool):
    if streaming:
        return JsonResponse({"ok": False, "message": message}, status=status)
    messages.error(request, message)
    return _back(chart)


def _sse(chart, events):
    try:
        for event in events:
            data = {"paragraphs": ai.paragraphs(event.text)} if event.kind == "done" else {"text": event.text}
            yield f"event: {event.kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    finally:
        events.close()  # a browser that left: the summary is finished and kept first
        ai.unlock(chart)


@require_POST
def ai_summary(request, public_id):
    chart = get_owned_chart(request, public_id)
    if chart.module != services.MODULE or not ai.is_available():
        raise Http404
    streaming = "text/event-stream" in request.headers.get("Accept", "")
    if summary := ai.saved(chart):
        if streaming:
            return JsonResponse({"ok": True, "paragraphs": ai.paragraphs(summary["text"])})
        return _back(chart)
    if request.POST.get("ai_consent") != "1":
        message = _("Yorum için açık rıza kutusunu işaretlemeniz gerekiyor.")
        return _ai_error(request, chart, message, 400, streaming)
    try:
        enforce(request, "tarot.ai")
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    if ai.cap_reached():
        message = _("Bugünkü yorum kotası doldu. Yarın yeniden deneyebilirsiniz.")
        return _ai_error(request, chart, message, 503, streaming)
    if not ai.lock(chart):
        return _ai_error(request, chart, _("Bu açılımın yorumu şu an hazırlanıyor."), 409, streaming)
    record_consent(
        request,
        DocumentKind.AI_PROCESSING,
        source=ConsentSource.CHART_FORM,
        metadata={"chart": str(chart.public_id)},
    )
    ai.count_one()
    events = ai.generate(chart)
    if streaming:
        response = StreamingHttpResponse(_sse(chart, events), content_type="text/event-stream; charset=utf-8")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"  # nginx: pass each event on at once
        return response
    # Without JavaScript: wait for the whole text, then show the reading again.
    last = None
    try:
        for last in events:  # noqa: B007 - only the final event matters
            pass
    finally:
        ai.unlock(chart)
    if last is None or last.kind != "done":
        messages.error(request, last.text if last else str(ai.FAILED))
    return _back(chart)
