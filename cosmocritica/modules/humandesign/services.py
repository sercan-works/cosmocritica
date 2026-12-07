"""Human Design on top of the platform's people & charts.

* :func:`ensure_design` — compute (or reuse) a person's stored design; records a
  :class:`DesignRevision` when a recomputation changes a headline attribute.
* :func:`create_personal` / :func:`create_composite` / :func:`create_penta` — the
  three chart kinds; each runs the platform order (policy → people → compute → save).
* :func:`refresh_chart` / :func:`refresh_person` / :func:`person_summaries` /
  :func:`export_person` — hooks the registry calls.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from cosmocritica.astro.provider import NodeMode
from cosmocritica.astro.timeutil import Resolution
from cosmocritica.charts.models import Chart, Person, Role, TimeAccuracy
from cosmocritica.charts.services import BirthData, MemberSpec, Owner, begin_chart, save_chart, upsert_person
from cosmocritica.core.ephemeris import get_provider
from cosmocritica.legal.models import ConsentSource, DocumentKind
from cosmocritica.legal.services import record_consent

from . import engine
from . import labels as L
from .engine.uncertainty import TRACKED, scan_window
from .models import DesignRevision, PersonDesign
from .models.design import TRACKED_ATTRIBUTES

MODULE = "humandesign"
PERSONAL, COMPOSITE, PENTA = "personal", "composite", "penta"
NODE_MODE = NodeMode.TRUE
#: An "approximate" time without a stated window is scanned ±1 hour.
DEFAULT_WINDOW_MINUTES = 60
META_KEYS = ("engine_version", "provider", "node_mode", "input_hash", "birth_utc", "design_utc")


# --- one person ------------------------------------------------------------------


def expected_hash(person: Person) -> str:
    return engine.input_hash(person.birth_utc, get_provider().id, NODE_MODE)


def time_window(person: Person):
    """UTC range of possible birth instants, or None when the time is exact."""
    if person.time_accuracy == TimeAccuracy.UNKNOWN:
        # Stored instant is local noon: scan the whole local day around it.
        return person.birth_utc - timedelta(hours=12), person.birth_utc + timedelta(hours=12) - timedelta(
            minutes=1
        )
    if person.time_accuracy == TimeAccuracy.APPROX:
        window = timedelta(minutes=person.time_window_minutes or DEFAULT_WINDOW_MINUTES)
        return person.birth_utc - window, person.birth_utc + window
    return None


def _design_fields(result: dict, uncertainty: dict | None) -> dict:
    activations = {"personality": result["personality"], "design": result["design"]}
    analysis = {k: v for k, v in result.items() if k not in ("personality", "design")}
    return {
        "engine_version": result["engine_version"],
        "input_hash": result["input_hash"],
        "provider": result["provider"],
        "node_mode": result["node_mode"],
        "birth_utc": datetime.fromisoformat(result["birth_utc"]),
        "design_utc": datetime.fromisoformat(result["design_utc"]),
        "activations": activations,
        "analysis": analysis,
        "uncertainty": uncertainty,
        "hd_type": result["type"],
        "projector_kind": result["projector_kind"] or "",
        "authority": result["authority"],
        "profile": result["profile"],
        "definition": result["definition"],
        "cross_key": result["cross"]["key"],
        "cross_angle": result["cross"]["angle"],
        "p_sun_gate": result["personality"]["sun"]["gate"],
        "variables": result["variables"]["notation"],
        "time_certain": uncertainty is None or set(TRACKED) <= set(uncertainty["certain"]),
    }


def compute_design_fields(person: Person) -> dict:
    provider = get_provider()
    result = engine.compute_personal(provider, person.birth_utc, NODE_MODE)
    window = time_window(person)
    uncertainty = scan_window(provider, *window, node_mode=NODE_MODE) if window else None
    return _design_fields(result, uncertainty)


@transaction.atomic
def ensure_design(
    person: Person, *, force: bool = False, reason: str = "engine"
) -> tuple[PersonDesign, bool]:
    """The person's design, computed now if missing or made from different input. (design, changed)."""
    design = PersonDesign.objects.select_for_update().filter(person=person).first()
    if design is not None and not force and design.input_hash == expected_hash(person):
        return design, False
    fields = compute_design_fields(person)
    if design is None:
        design = PersonDesign.objects.create(person=person, **fields)
        return design, True
    before, old_version = design.tracked(), design.engine_version
    for name, value in fields.items():
        setattr(design, name, value)
    design.save()
    after = design.tracked()
    changes = {k: [before[k], after[k]] for k in TRACKED_ATTRIBUTES if before[k] != after[k]}
    if changes:
        DesignRevision.objects.create(
            person=person,
            from_version=old_version,
            to_version=design.engine_version,
            reason=reason,
            changes=changes,
        )
    return design, True


# --- charts ----------------------------------------------------------------------


@dataclass(frozen=True)
class PersonEntry:
    """One person as a form produced it: a saved person, or new birth data."""

    saved: Person | None = None
    data: BirthData | None = None
    resolution: Resolution | None = None
    role: str = ""
    label: str = ""


def _person(owner: Owner, entry: PersonEntry, request) -> Person:
    if entry.saved is not None:
        return entry.saved
    assert entry.data is not None
    person, _created = upsert_person(owner, entry.data, request=request, resolution=entry.resolution)
    return person


def group_hash(designs: Sequence[PersonDesign]) -> str:
    payload = "|".join(d.input_hash for d in designs) + f"|{engine.ENGINE_VERSION.rsplit('.', 1)[0]}"
    return hashlib.sha256(payload.encode()).hexdigest()


def compute_group(kind: str, designs: Sequence[PersonDesign]) -> dict:
    results = [d.as_result() for d in designs]
    if kind == COMPOSITE:
        return engine.compute_composite(*results)
    return engine.compute_penta(results)


def _short_names(people: Sequence[Person], limit: int = 120) -> str:
    names = ", ".join(p.name for p in people)
    return names if len(names) <= limit else names[: limit - 1] + "…"


# begin_chart() runs *outside* the transaction so a policy denial's log entry is not rolled back.


def create_personal(request, entry: PersonEntry) -> Chart:
    owner = begin_chart(request, MODULE, PERSONAL)
    with transaction.atomic():
        person = _person(owner, entry, request)
        design, _ = ensure_design(person)
        role = entry.role or (Role.SELF if person.is_self else Role.OTHER)
        return save_chart(
            request,
            owner,
            module=MODULE,
            kind=PERSONAL,
            title=person.name,
            members=[MemberSpec(person, role)],
            engine_version=design.engine_version,
            input_hash=design.input_hash,
        )


def _create_group(request, kind: str, entries: Sequence[PersonEntry], title: str) -> Chart:
    owner = begin_chart(request, MODULE, kind)
    with transaction.atomic():
        return _save_group(request, owner, kind, entries, title)


def _save_group(request, owner: Owner, kind: str, entries: Sequence[PersonEntry], title: str) -> Chart:
    people = [_person(owner, e, request) for e in entries]
    if not title:
        title = _short_names(people)
    designs = [ensure_design(p)[0] for p in people]
    result = compute_group(kind, designs)
    chart = save_chart(
        request,
        owner,
        module=MODULE,
        kind=kind,
        title=title,
        members=[MemberSpec(p, e.role or Role.OTHER, e.label) for p, e in zip(people, entries, strict=True)],
        result=result,
        engine_version=result["engine_version"],
        input_hash=group_hash(designs),
    )
    # The submitter declared they may enter these people's data (KVKK); keep proof per chart.
    record_consent(
        request,
        DocumentKind.THIRD_PARTY,
        source=ConsentSource.CHART_FORM,
        metadata={"chart": str(chart.public_id), "kind": f"{MODULE}.{kind}", "people": len(people)},
    )
    return chart


def create_composite(request, entries: Sequence[PersonEntry]) -> Chart:
    names = [e.saved.name if e.saved else e.data.name for e in entries]  # type: ignore[union-attr]
    return _create_group(request, COMPOSITE, entries, " & ".join(n.strip() for n in names))


def create_penta(request, entries: Sequence[PersonEntry]) -> Chart:
    return _create_group(request, PENTA, entries, "")


def chart_designs(chart: Chart) -> list[tuple[object, PersonDesign]]:
    """``[(member, design), …]`` in member order, computing any missing design."""
    members = list(chart.members.select_related("person").order_by("order"))
    return [(m, ensure_design(m.person)[0]) for m in members]


def refresh_chart(chart: Chart) -> bool:
    """Registry hook: bring a chart made by an older engine (or from edited birth data) up to date."""
    members = list(chart.members.select_related("person").order_by("order"))
    results = [ensure_design(m.person) for m in members]
    designs = [d for d, _changed in results]
    any_person_changed = any(changed for _d, changed in results)
    if chart.kind == PERSONAL:
        expected = designs[0].input_hash if designs else ""
        if chart.input_hash == expected:
            return any_person_changed
        chart.input_hash, chart.engine_version = expected, designs[0].engine_version
        chart.computed_at = timezone.now()
        chart.save(update_fields=["input_hash", "engine_version", "computed_at", "updated_at"])
        return True
    expected = group_hash(designs)
    if chart.input_hash == expected and chart.result and not any_person_changed:
        return False
    chart.result = compute_group(chart.kind, designs)
    chart.input_hash, chart.engine_version = expected, chart.result["engine_version"]
    chart.computed_at = timezone.now()
    chart.save(update_fields=["result", "input_hash", "engine_version", "computed_at", "updated_at"])
    return True


def refresh_person(person: Person, reason: str = "edit") -> bool:
    """Registry hook: recompute a person's design after their birth data was edited."""
    with transaction.atomic():
        _design, changed = ensure_design(person, reason=reason)
    return changed


def person_summaries(people: Sequence[Person]) -> dict[int, str]:
    """Registry hook: "Jeneratör · 2/4 · Sakral" per person, from stored designs (one query)."""
    rows = PersonDesign.objects.filter(person__in=list(people)).values_list(
        "person_id", "hd_type", "profile", "authority"
    )
    return {
        pk: " · ".join(
            str(part)
            for part in (L.label(L.TYPES, hd_type), profile, L.label(L.AUTHORITIES, authority))
            if part
        )
        for pk, hd_type, profile, authority in rows
    }


def export_person(person: Person) -> dict:
    """Registry hook: this module's data about a person, for the owner's data export."""
    design = PersonDesign.objects.filter(person=person).first()
    if design is None:
        return {}
    return {
        "engine_version": design.engine_version,
        "birth_utc": design.birth_utc.isoformat(),
        "design_utc": design.design_utc.isoformat(),
        "type": design.hd_type,
        "authority": design.authority,
        "profile": design.profile,
        "definition": design.definition,
        "incarnation_cross": design.cross_key,
        "variables": design.variables,
        "activations": design.activations,
    }
