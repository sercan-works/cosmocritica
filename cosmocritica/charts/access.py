"""Who may see or change a person/chart.

* Owner = the account that owns it, or — for unclaimed rows — the browser
  (visitor cookie) that created it.
* Charts shared "by link" are viewable by anyone holding the UUID URL.
* Staff with the ``charts.view_chart`` permission can open any chart.
Everything else answers 404 (never 403), so URLs don't leak existence.
"""

from __future__ import annotations

from django.http import Http404

from .models import Chart, Person, Visibility


def is_owner(request, obj: Person | Chart) -> bool:
    if obj.deleted_at is not None:
        return False
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return obj.owner_id == user.pk
    visitor_id = getattr(request, "visitor_id", None)
    return obj.owner_id is None and visitor_id is not None and obj.visitor_id == visitor_id


def is_staff_viewer(request) -> bool:
    user = getattr(request, "user", None)
    return bool(user and user.is_authenticated and user.is_staff and user.has_perm("charts.view_chart"))


def can_view(request, chart: Chart) -> bool:
    if chart.deleted_at is not None:
        return False
    return is_owner(request, chart) or chart.visibility == Visibility.LINK or is_staff_viewer(request)


def get_viewable_chart(request, public_id) -> Chart:
    chart = Chart.objects.filter(public_id=public_id).first()
    if chart is None or not can_view(request, chart):
        raise Http404
    return chart


def get_owned_chart(request, public_id) -> Chart:
    chart = Chart.objects.filter(public_id=public_id).first()
    if chart is None or not is_owner(request, chart):
        raise Http404
    return chart


def get_owned_person(request, public_id) -> Person:
    person = Person.objects.filter(public_id=public_id).first()
    if person is None or not is_owner(request, person):
        raise Http404
    return person
