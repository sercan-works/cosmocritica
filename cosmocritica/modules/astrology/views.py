"""Astrology pages: landing page, the chart forms and the chart pages.

* valid POST → 302 to ``/harita/<uuid>/`` (works without JavaScript); the transit
  entry lands on the natal chart's transit calendar (``?takvim=``)
* a natal or synastry chart opens on its plain-language reading; ``?teknik``
  shows the calculation details; a natal chart's ``?takvim=`` is the transit calendar
  (a month of days and the chosen day's reading)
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
from cosmocritica.legal.models import DocumentKind
from cosmocritica.legal.services import current_document

from . import daily_reading, presenters, reading, services, synastry_reading
from .forms import NatalChartForm, SynastryChartForm, SynastryFormSet

#: Query flag of the natal chart's technical view (degrees, cusps, aspects, settings).
TECHNICAL = "teknik"
PERSON_TEMPLATE = "astrology/create_natal.html"
GROUP_TEMPLATE = "astrology/create_synastry.html"


def index(request):
    return render(request, "astrology/index.html", {"module": registry.get(services.MODULE)})


def _saved_people(request) -> list[Person]:
    return list(Person.objects.owned_by(request).order_by("name", "birth_date")[:200])


def _error_fields(form) -> set[str]:
    if hasattr(form, "forms"):  # formset
        names = {name for f in form.forms for name in f.errors}
        return names | ({"members"} if form.non_form_errors() else set())
    return set(form.errors)


def _invalid(request, kind: str, template: str, context: dict, forms: list):
    bot = next((f.bot_reason for f in forms if getattr(f, "bot_reason", None)), None)
    fields = sorted({name for f in forms for name in _error_fields(f)})
    # Field names only: the submitted values are personal data and never go into the log.
    log_event(
        request,
        EventType.FORM_INVALID,
        object_type=f"{services.MODULE}.{kind}",
        metadata={"fields": fields, **({"bot": bot} if bot else {})},
        meaningful=False,
    )
    request.activity_logged = True
    return render(request, template, context, status=422)


def _person_chart(request, kind: str, create, *, suffix: str = ""):
    form = NatalChartForm(request.POST or None, people=_saved_people(request))
    context = {"chart_kind": get_kind(services.MODULE, kind), "form": form}
    if request.method != "POST":
        return render(request, PERSON_TEMPLATE, context)
    if not form.is_valid():
        return _invalid(request, kind, PERSON_TEMPLATE, context, [form])
    try:
        chart = create(request, form.entry())
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return redirect(chart.get_absolute_url() + suffix)


@require_http_methods(["GET", "POST"])
def natal_create(request):
    return _person_chart(request, services.NATAL, services.create_natal)


@require_http_methods(["GET", "POST"])
def transit_create(request):
    return _person_chart(request, services.TRANSIT, services.open_transits, suffix=f"?{daily_reading.FLAG}=")


@require_http_methods(["GET", "POST"])
def synastry_create(request):
    kind = services.SYNASTRY
    data = request.POST if request.method == "POST" else None
    form = SynastryChartForm(data)
    formset = SynastryFormSet(data, prefix="members", people=_saved_people(request))
    context = {
        "chart_kind": get_kind(services.MODULE, kind),
        "third_party_document": current_document(DocumentKind.THIRD_PARTY),
        "form": form,
        "formset": formset,
    }
    if request.method != "POST":
        return render(request, GROUP_TEMPLATE, context)
    form_ok, formset_ok = form.is_valid(), formset.is_valid()
    if not (form_ok and formset_ok):
        return _invalid(request, kind, GROUP_TEMPLATE, context, [form, formset])
    try:
        chart = services.create_synastry(request, formset.entries())
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return redirect(chart)


def chart_detail(request, chart):
    """Registry hook: render one astrology chart (ownership was checked by the dispatcher)."""
    base = {"chart": chart, "is_own": getattr(request, "chart_is_own", False)}
    if chart.kind == services.SYNASTRY:
        pairs = services.chart_natals(chart)
        if TECHNICAL in request.GET:
            context = {**base, **presenters.synastry_context(pairs, chart.result)}
            return render(request, "astrology/chart_synastry_technical.html", context)
        context = {**base, **synastry_reading.synastry_reading_context(pairs, chart.result)}
        return render(request, "astrology/chart_synastry.html", context)
    member, natal = services.chart_natal(chart)
    if daily_reading.FLAG in request.GET:
        raw = request.GET.get(daily_reading.FLAG, "")
        month, selected, invalid = services.parse_calendar(raw)
        sky = services.calendar_sky(natal, *daily_reading.grid_span(month))
        context = {
            **base,
            **daily_reading.calendar_context(member, natal, month, selected, sky),
            "calendar_invalid": invalid,
            "transit_range": services.TRANSIT_RANGE,
        }
        return render(request, "astrology/chart_calendar.html", context)
    if "transit" in request.GET:
        raw = request.GET.get("transit", "")
        day = services.parse_transit_day(raw)
        data = services.transits_for(natal, services.transit_moment(day))
        context = {
            **base,
            **presenters.transit_context(member, natal, data, day.isoformat() if day else ""),
            "transit_day_invalid": bool(raw.strip()) and day is None,
            "transit_range": services.TRANSIT_RANGE,
        }
        return render(request, "astrology/chart_transit.html", context)
    if TECHNICAL in request.GET:
        context = {**base, **presenters.natal_context(member, natal)}
        return render(request, "astrology/chart_natal_technical.html", context)
    return render(request, "astrology/chart_natal.html", {**base, **reading.reading_context(member, natal)})
