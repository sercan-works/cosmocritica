"""Human Design in the owner's admin: dashboard distributions and the person-page preview."""

from __future__ import annotations

from django.db.models import Count
from django.template.loader import render_to_string
from django.utils.translation import gettext as _

from cosmocritica.charts.models import Person

from . import labels as L
from .bodygraph.state import state_from_topology
from .kb_sections import kb_url
from .models import IncarnationCross, PersonDesign


def _distribution(field: str, labels) -> list[dict]:
    rows = list(
        PersonDesign.objects.filter(person__deleted_at__isnull=True)
        .values(field)
        .annotate(n=Count("pk"))
        .order_by("-n", field)
    )
    total = sum(r["n"] for r in rows) or 1
    items = []
    for r in rows:
        percent = round(100 * r["n"] / total)
        items.append(
            {
                "label": str(L.label(labels, r[field])),
                "value": r["n"],
                "percent": percent,
                "note": f"{r['n']} · %{percent}",
            }
        )
    return items


def dashboard_panels() -> list[dict]:
    return [
        {"title": _("Human Design · tip dağılımı"), "items": _distribution("hd_type", L.TYPES)},
        {"title": _("Human Design · otorite dağılımı"), "items": _distribution("authority", L.AUTHORITIES)},
    ]


def person_preview(person: Person) -> str:
    design = PersonDesign.objects.filter(person=person).first()
    if design is None:
        return ""
    cross = IncarnationCross.objects.filter(key=design.cross_key).values_list("title", flat=True).first()
    facts = [
        (L.label(L.TYPES, design.hd_type), kb_url("type", design.hd_type)),
        (L.label(L.AUTHORITIES, design.authority), kb_url("authority", design.authority)),
        (design.profile, kb_url("profile", design.profile)),
        (L.label(L.DEFINITIONS, design.definition), kb_url("definition", design.definition)),
        (cross or "", kb_url("cross", design.cross_key)),
    ]
    return render_to_string(
        "humandesign/admin/person_preview.html",
        {
            "design": design,
            "state": state_from_topology(design.analysis),
            "facts": [(str(label), url) for label, url in facts if label],
            "variables": design.variables,
            "prefix": f"adm{person.pk}",
        },
    )
