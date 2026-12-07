"""Module-agnostic chart URLs: the "new chart" chooser and /harita/<uuid>/ dispatch."""

from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils.cache import patch_cache_control
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from cosmocritica.core.modules import is_enabled
from cosmocritica.core.policy import wants_json
from cosmocritica.core.registry import registry

from . import services
from .access import get_owned_chart, get_viewable_chart, is_owner
from .models import Visibility


def new(request):
    modules = [m for m in registry.enabled() if m.chart_kinds]
    return render(request, "charts/new.html", {"modules": modules})


def detail(request, public_id):
    chart = get_viewable_chart(request, public_id)
    descriptor = registry.get(chart.module)
    if descriptor is None or descriptor.detail_view is None or not is_enabled(chart.module):
        raise Http404
    services.ensure_fresh(request, chart)
    request.chart_is_own = is_owner(request, chart)
    response = descriptor.detail_view(request, chart)
    if response.status_code == 200:
        services.record_view(request, chart)
    response["X-Robots-Tag"] = "noindex, nofollow"
    patch_cache_control(response, private=True, no_cache=True)
    return response


@require_http_methods(["GET", "POST"])
def delete(request, public_id):
    chart = get_owned_chart(request, public_id)
    if request.method == "POST":
        services.soft_delete_chart(request, chart)
        if wants_json(request):
            return JsonResponse({"ok": True})
        messages.success(request, _("“%(title)s” silindi.") % {"title": chart.title})
        return redirect("accounts:charts" if request.user.is_authenticated else "core:home")
    return render(request, "charts/delete.html", {"chart": chart})


@require_POST
def share(request, public_id):
    chart = get_owned_chart(request, public_id)
    visibility = request.POST.get("visibility", "")
    if visibility not in Visibility.values:
        return JsonResponse({"ok": False, "code": "invalid"}, status=400)
    services.set_visibility(request, chart, visibility)
    if wants_json(request):
        return JsonResponse({"ok": True, "visibility": chart.visibility, "url": chart.get_absolute_url()})
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()):
        return redirect(next_url)
    return redirect(chart)
