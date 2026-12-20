"""The three chart forms. One endpoint per kind serves the page, the plain POST and the hero's fetch.

* valid POST → 302 to ``/harita/<uuid>/`` (works without JavaScript)
* valid POST with ``Accept: application/json`` → ``{ok, chart, bodygraph, html: {summary}}``
* invalid → 422 with the form re-rendered (``html.form`` in the JSON variant)
* access policy denial → 403/429 (page or JSON envelope)
"""

from __future__ import annotations

from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.charts.models import Person
from cosmocritica.charts.services import get_kind
from cosmocritica.core.policy import PolicyDenied, denied_response, wants_json
from cosmocritica.legal.models import DocumentKind
from cosmocritica.legal.services import current_document

from .. import presenters, services
from ..bodygraph.demo import personal_state
from ..forms import CompositeFormSet, GroupChartForm, PentaFormSet, PersonalChartForm

TEMPLATES = {
    services.PERSONAL: "humandesign/create_personal.html",
    services.COMPOSITE: "humandesign/create_group.html",
    services.PENTA: "humandesign/create_group.html",
}
FORMSETS = {services.COMPOSITE: CompositeFormSet, services.PENTA: PentaFormSet}


def saved_people(request) -> list[Person]:
    return list(Person.objects.owned_by(request).order_by("name", "birth_date")[:200])


def chart_envelope(request, chart) -> dict:
    pairs = services.chart_designs(chart)
    context = {"chart": chart, "show_full_link": True, **presenters.chart_context(chart, pairs)}
    template = f"humandesign/chart_{chart.kind}.html#summary"
    return {
        "ok": True,
        "chart": {
            "id": str(chart.public_id),
            "url": chart.get_absolute_url(),
            "title": chart.title,
            "kind": chart.kind,
        },
        "bodygraph": context["bodygraph_state"],
        "html": {"summary": render_to_string(template, context, request=request)},
    }


def _created(request, chart):
    if wants_json(request):
        return JsonResponse(chart_envelope(request, chart), status=201)
    return redirect(chart)


def _error_fields(form) -> set[str]:
    if hasattr(form, "forms"):  # formset
        names = {name for f in form.forms for name in f.errors}
        return names | ({"members"} if form.non_form_errors() else set())
    return set(form.errors)


def _invalid(request, kind: str, context: dict, forms: list):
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
    template = TEMPLATES[kind]
    if wants_json(request):
        errors = {}
        for form in forms:
            if hasattr(form, "forms"):  # formset
                errors["members"] = [f.errors.get_json_data() for f in form.forms]
                errors["members_all"] = [str(e) for e in form.non_form_errors()]
            else:
                errors.update(form.errors.get_json_data())
        return JsonResponse(
            {
                "ok": False,
                "code": "invalid",
                "message": _("Lütfen işaretli alanları düzeltin."),
                "errors": errors,
                "html": {
                    "form": render_to_string(_form_partial(request, template), context, request=request)
                },
            },
            status=422,
        )
    return render(request, template, context, status=422)


def _form_partial(request, template: str) -> str:
    """The hero posts ``_variant=hero`` so a 422 re-renders its compact form, not the full page form."""
    if request.POST.get("_variant") == "hero":
        return "humandesign/hero.html#hero_form"
    return f"{template}#form"


def _page_context(kind: str, **extra) -> dict:
    chart_kind = get_kind(services.MODULE, kind)
    return {
        "chart_kind": chart_kind,
        "third_party_document": current_document(DocumentKind.THIRD_PARTY),
        **extra,
    }


@require_http_methods(["GET", "POST"])
def personal(request):
    kind = services.PERSONAL
    people = saved_people(request)
    form = PersonalChartForm(request.POST or None, people=people)
    # sample_bodygraph: a fixed sample drawn as line art beside the form.
    context = _page_context(kind, form=form, sample_bodygraph=personal_state())
    if request.method != "POST":
        return render(request, TEMPLATES[kind], context)
    if not form.is_valid():
        return _invalid(request, kind, context, [form])
    try:
        chart = services.create_personal(request, form.entry())
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return _created(request, chart)


def _group(request, kind: str, create):
    people = saved_people(request)
    data = request.POST if request.method == "POST" else None
    form = GroupChartForm(data)
    formset = FORMSETS[kind](data, prefix="members", people=people)
    context = {**_page_context(kind, form=form, formset=formset), "kind": kind}
    if request.method != "POST":
        return render(request, TEMPLATES[kind], context)
    form_ok, formset_ok = form.is_valid(), formset.is_valid()
    if not (form_ok and formset_ok):
        return _invalid(request, kind, context, [form, formset])
    try:
        chart = create(request, formset.entries())
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return _created(request, chart)


@require_http_methods(["GET", "POST"])
def composite(request):
    return _group(request, services.COMPOSITE, services.create_composite)


@require_http_methods(["GET", "POST"])
def penta(request):
    return _group(request, services.PENTA, services.create_penta)
