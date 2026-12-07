"""The user panel: my charts, my people, settings, my data, delete account.

Module-agnostic: chart kinds, person summaries, recomputation and export all come
from the module registry, so a new module shows up here without changes.
"""

from __future__ import annotations

import json

from allauth.account.models import EmailAddress
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.charts import services as chart_services
from cosmocritica.charts.access import get_owned_person
from cosmocritica.charts.forms import PersonEditForm
from cosmocritica.charts.models import Chart, Person, Visibility
from cosmocritica.core.policy import PolicyDenied, denied_response, enforce
from cosmocritica.core.registry import registry
from cosmocritica.legal.models import ConsentSource, DocumentKind
from cosmocritica.legal.services import record_consent

from .forms import AccountSettingsForm, DeleteAccountForm
from .services import delete_account, export_user_data

PAGE_SIZE = 20


def _kinds() -> dict[str, object]:
    return {kind.id: kind for module in registry.all() for kind in module.chart_kinds}


def _decorate_charts(charts) -> list[Chart]:
    kinds = _kinds()
    for chart in charts:
        kind = kinds.get(f"{chart.module}.{chart.kind}")
        chart.kind_title = kind.title if kind else chart.kind
        chart.is_shared = chart.visibility == Visibility.LINK
    return charts


def _decorate_people(people) -> list[Person]:
    people = list(people)
    summaries = [
        (d, d.person_summarizer(people)) for d in registry.enabled() if d.person_summarizer is not None
    ]
    for person in people:
        person.summaries = [(d.name, found[person.pk]) for d, found in summaries if found.get(person.pk)]
    return people


def _people_qs(request):
    live_charts = Q(memberships__chart__deleted_at__isnull=True)
    return (
        Person.objects.owned_by(request)
        .annotate(chart_count=Count("memberships", filter=live_charts))
        .order_by("-created_at", "-pk")
    )


def _panel(request, template: str, context: dict, section: str, **kwargs):
    return render(request, f"accounts/panel/{template}", {"section": section, **context}, **kwargs)


@login_required
def overview(request):
    charts = Chart.objects.owned_by(request)
    context = {
        "chart_total": charts.count(),
        "people_total": Person.objects.owned_by(request).count(),
        "recent_charts": _decorate_charts(
            list(charts.annotate(member_count=Count("members")).order_by("-created_at", "-pk")[:5])
        ),
        "modules": [m for m in registry.enabled() if m.chart_kinds],
        "email_verified": EmailAddress.objects.filter(user=request.user, verified=True).exists(),
    }
    return _panel(request, "overview.html", context, "overview")


@login_required
def charts(request):
    kinds = _kinds()
    # An aggregate annotation drops Meta.ordering; pagination needs a stable order.
    qs = (
        Chart.objects.owned_by(request).annotate(member_count=Count("members")).order_by("-created_at", "-pk")
    )
    selected = request.GET.get("tur", "")
    if selected in kinds:
        module, kind = selected.split(".", 1)
        qs = qs.filter(module=module, kind=kind)
    else:
        selected = ""
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("sayfa"))
    _decorate_charts(page.object_list)
    used = set(Chart.objects.owned_by(request).values_list("module", "kind").distinct())
    filters = [k for key, k in kinds.items() if tuple(key.split(".", 1)) in used]
    context = {"page": page, "filters": filters, "selected": selected}
    return _panel(request, "charts.html", context, "charts")


@login_required
def people(request):
    page = Paginator(_people_qs(request), PAGE_SIZE).get_page(request.GET.get("sayfa"))
    page.object_list = _decorate_people(page.object_list)
    return _panel(request, "people.html", {"page": page}, "people")


@login_required
@require_http_methods(["GET", "POST"])
def person_edit(request, public_id):
    person = get_owned_person(request, public_id)
    form = PersonEditForm(request.POST or None, person=person)
    if request.method == "POST":
        try:
            enforce(request, "person.edit")
        except PolicyDenied as denied:
            return denied_response(request, denied.decision)
        if form.is_valid():
            update = chart_services.update_person(
                request, person, form.cleaned_data["birth"], form.cleaned_data["resolution"]
            )
            if not update.any:
                messages.info(request, _("Değişiklik yok."))
            elif update.moment_changed:
                messages.success(
                    request,
                    _("“%(name)s” güncellendi; haritaları yeni doğum bilgisiyle yeniden hesaplandı.")
                    % {"name": person.name},
                )
            else:
                messages.success(request, _("“%(name)s” güncellendi.") % {"name": person.name})
            return redirect("accounts:people")
    charts = _decorate_charts(list(chart_services.person_charts(person)))
    context = {"person": person, "form": form, "pf": form, "charts": charts}
    status = 422 if form.is_bound and form.errors else 200
    return _panel(request, "person_edit.html", context, "people", status=status)


@login_required
@require_http_methods(["GET", "POST"])
def person_delete(request, public_id):
    person = get_owned_person(request, public_id)
    if request.method == "POST":
        count = chart_services.soft_delete_person(request, person)
        messages.success(
            request,
            _("“%(name)s” ve %(count)s harita silindi.") % {"name": person.name, "count": count}
            if count
            else _("“%(name)s” silindi.") % {"name": person.name},
        )
        return redirect("accounts:people")
    charts = _decorate_charts(list(chart_services.person_charts(person)))
    return _panel(request, "person_delete.html", {"person": person, "charts": charts}, "people")


@login_required
@require_http_methods(["GET", "POST"])
def account_settings(request):
    user = request.user
    was_opted_in = user.marketing_opt_in
    form = AccountSettingsForm(request.POST or None, instance=user)
    if request.method == "POST" and form.is_valid():
        if form.has_changed():
            form.save()
            log_event(request, EventType.SETTINGS_CHANGED, metadata={"fields": form.changed_data})
            if user.marketing_opt_in != was_opted_in:
                record_consent(
                    request,
                    DocumentKind.MARKETING_CONSENT,
                    granted=user.marketing_opt_in,
                    source=ConsentSource.PANEL,
                )
            messages.success(request, _("Ayarlarınız kaydedildi."))
        return redirect("accounts:settings")
    return _panel(request, "settings.html", {"form": form}, "settings")


@login_required
@require_http_methods(["GET", "POST"])
def my_data(request):
    if request.method == "POST":
        try:
            enforce(request, "account.export")
        except PolicyDenied as denied:
            return denied_response(request, denied.decision)
        data = export_user_data(request.user)
        log_event(
            request,
            EventType.DATA_EXPORTED,
            metadata={"people": len(data["people"]), "charts": len(data["charts"])},
        )
        response = HttpResponse(
            json.dumps(data, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8"
        )
        filename = f"cosmocritica-verilerim-{timezone.localdate():%Y%m%d}.json"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        return response
    context = {
        "chart_total": Chart.objects.filter(owner=request.user).count(),
        "people_total": Person.objects.filter(owner=request.user).count(),
    }
    return _panel(request, "data.html", context, "data")


@login_required
@require_http_methods(["GET", "POST"])
def account_delete(request):
    form = DeleteAccountForm(request.POST or None, user=request.user)
    if request.method == "POST":
        try:
            enforce(request, "account.delete")
        except PolicyDenied as denied:
            return denied_response(request, denied.decision)
        if form.is_valid():
            delete_account(request, request.user)
            messages.success(request, _("Hesabınız ve bütün verileriniz silindi. Hoşça kalın."))
            return redirect("core:home")
    context = {
        "form": form,
        "chart_total": Chart.objects.owned_by(request).count(),
        "people_total": Person.objects.owned_by(request).count(),
    }
    status = 422 if form.is_bound and form.errors else 200
    return _panel(request, "delete.html", context, "delete", status=status)
