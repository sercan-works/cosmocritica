"""Astrology pages: the landing page, the natal chart form and the natal chart page.

* valid POST → 302 to ``/harita/<uuid>/`` (works without JavaScript)
* invalid → 422 with the form re-rendered
* access policy denial → 403/429
"""

from __future__ import annotations

from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.charts.models import Person
from cosmocritica.charts.services import get_kind
from cosmocritica.core.policy import PolicyDenied, denied_response
from cosmocritica.core.registry import registry

from . import presenters, services
from .forms import NatalChartForm

CREATE_TEMPLATE = "astrology/create_natal.html"


def index(request):
    return render(request, "astrology/index.html", {"module": registry.get(services.MODULE)})


def _invalid(request, form, context):
    fields = sorted(form.errors)
    bot = getattr(form, "bot_reason", None)
    # Field names only: the submitted values are personal data and never go into the log.
    log_event(
        request,
        EventType.FORM_INVALID,
        object_type=f"{services.MODULE}.{services.NATAL}",
        metadata={"fields": fields, **({"bot": bot} if bot else {})},
        meaningful=False,
    )
    request.activity_logged = True
    return render(request, CREATE_TEMPLATE, context, status=422)


@require_http_methods(["GET", "POST"])
def natal_create(request):
    people = list(Person.objects.owned_by(request).order_by("name", "birth_date")[:200])
    form = NatalChartForm(request.POST or None, people=people)
    context = {"chart_kind": get_kind(services.MODULE, services.NATAL), "form": form}
    if request.method != "POST":
        return render(request, CREATE_TEMPLATE, context)
    if not form.is_valid():
        return _invalid(request, form, context)
    try:
        chart = services.create_natal(request, form.entry())
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return redirect(chart)


def chart_detail(request, chart):
    """Registry hook: render one astrology chart (ownership was checked by the dispatcher)."""
    member, natal = services.chart_natal(chart)
    context = {
        "chart": chart,
        "is_own": getattr(request, "chart_is_own", False),
        **presenters.natal_context(member, natal),
    }
    return render(request, f"astrology/chart_{chart.kind}.html", context)
