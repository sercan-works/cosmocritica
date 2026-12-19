"""Astrology in the owner's admin: dashboard distributions and the person-page preview."""

from __future__ import annotations

from collections import Counter

from django.db.models import Count
from django.template.loader import render_to_string
from django.utils.translation import gettext as _

from cosmocritica.charts.models import Person

from . import labels as L
from . import presenters
from .models import PersonNatal


def _items(counter: Counter) -> list[dict]:
    total = sum(counter.values()) or 1
    items = []
    for sign, n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])):
        percent = round(100 * n / total)
        items.append(
            {"label": L.label(L.SIGNS, sign), "value": n, "percent": percent, "note": f"{n} · %{percent}"}
        )
    return items


def dashboard_panels() -> list[dict]:
    # One grouped query feeds both distributions (the dashboard has a query budget).
    rows = (
        PersonNatal.objects.filter(person__deleted_at__isnull=True)
        .values_list("sun_sign", "asc_sign")
        .annotate(n=Count("pk"))
        .order_by()
    )
    suns: Counter = Counter()
    rising: Counter = Counter()
    for sun, asc, n in rows:
        suns[sun] += n
        if asc:
            rising[asc] += n
    return [
        {"title": _("Astroloji · Güneş burcu dağılımı"), "items": _items(suns)},
        {"title": _("Astroloji · yükselen dağılımı"), "items": _items(rising)},
    ]


def person_preview(person: Person) -> str:
    natal = PersonNatal.objects.filter(person=person).first()
    if natal is None:
        return ""
    return render_to_string(
        "astrology/admin/person_preview.html",
        {
            "natal": natal,
            "facts": [a for a in presenters.headline(natal.result) if a.value],
            "names": L.wheel_names(),
            "titles": presenters.body_titles(natal.result),
            "prefix": f"adm-wh-{person.pk}",
        },
    )
