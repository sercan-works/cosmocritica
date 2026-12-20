"""Tarot pages: landing page, the four reading forms and the reading page.

* valid POST → 302 to ``/harita/<uuid>/`` (works without JavaScript)
* the card of the day is drawn once a day: the form opens today's reading if it exists
* invalid → 422 with the form re-rendered
* access policy denial → 403/429
"""

from __future__ import annotations

from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.charts.services import get_kind
from cosmocritica.core.policy import PolicyDenied, denied_response
from cosmocritica.core.registry import registry

from . import labels as L
from . import presenters, services
from .engine import spread
from .engine.spreads import CELTIC, DAILY, RELATIONSHIP, THREE
from .forms import ReadingForm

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
    }
    return render(request, "tarot/reading.html", context)
