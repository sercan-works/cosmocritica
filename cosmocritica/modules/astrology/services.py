"""Western astrology on top of the platform's people & charts.

* :func:`ensure_natal` — compute (or reuse) a person's stored natal chart.
* :func:`create_natal` — the natal chart kind; runs the platform order
  (policy → person → compute → save).
* :func:`refresh_chart` / :func:`refresh_person` / :func:`person_summaries` /
  :func:`export_person` — hooks the registry calls.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from cosmocritica.astro.houses import DEFAULT_SYSTEM
from cosmocritica.astro.provider import NodeMode
from cosmocritica.charts.models import Chart, Person, Role, TimeAccuracy
from cosmocritica.charts.services import (
    MemberSpec,
    PersonEntry,
    begin_chart,
    birth_window,
    person_from_entry,
    save_chart,
)
from cosmocritica.core.ephemeris import get_provider

from . import engine
from . import labels as L
from .engine.uncertainty import scan_window
from .models import PersonNatal

MODULE = "astrology"
NATAL = "natal"
NODE_MODE = NodeMode.TRUE
HOUSE_SYSTEM = DEFAULT_SYSTEM
#: Attributes that make a chart "certain" when they do not change across the birth window.
KEY_ATTRIBUTES = ("sign:sun", "sign:moon", "asc_sign")
#: Without a birth time the whole day is possible: only planet signs mean anything then.
SIGN_PREFIX = "sign:"


# --- one person ------------------------------------------------------------------


def time_known(person: Person) -> bool:
    return person.time_accuracy != TimeAccuracy.UNKNOWN


def expected_hash(person: Person) -> str:
    return engine.input_hash(
        person.birth_utc,
        get_provider().id,
        latitude=float(person.latitude),
        longitude=float(person.longitude),
        house_system=HOUSE_SYSTEM,
        node_mode=NODE_MODE,
        time_known=time_known(person),
    )


def _signs_only(scan: dict) -> dict:
    """Drop rising sign, MC and houses from a full-day scan: they take every value in a day."""
    attributes = {k: v for k, v in scan["attributes"].items() if k.startswith(SIGN_PREFIX)}
    changing = {k: v for k, v in scan["changing"].items() if k.startswith(SIGN_PREFIX)}
    return {
        **scan,
        "attributes": attributes,
        "certain": [k for k in scan["certain"] if k in attributes],
        "changing": changing,
    }


def compute_uncertainty(person: Person) -> dict | None:
    window = birth_window(person)
    if window is None:
        return None
    scan = scan_window(
        get_provider(),
        *window,
        float(person.latitude),
        float(person.longitude),
        house_system=HOUSE_SYSTEM,
        node_mode=NODE_MODE,
    )
    return scan if time_known(person) else _signs_only(scan)


def is_time_certain(uncertainty: dict | None) -> bool:
    if uncertainty is None:
        return True
    tracked = [k for k in KEY_ATTRIBUTES if k in uncertainty["attributes"]]
    return set(tracked) <= set(uncertainty["certain"])


def natal_fields(result: dict, uncertainty: dict | None) -> dict:
    houses, angles = result["houses"], result["angles"]
    return {
        "engine_version": result["engine_version"],
        "input_hash": result["input_hash"],
        "provider": result["provider"],
        "node_mode": result["node_mode"],
        "house_system": houses["requested"] if houses else HOUSE_SYSTEM,
        "house_system_used": houses["system"] if houses else "",
        "birth_utc": datetime.fromisoformat(result["birth_utc"]),
        "time_known": result["time_known"],
        "result": result,
        "uncertainty": uncertainty,
        "sun_sign": result["bodies"]["sun"]["sign"],
        "moon_sign": result["bodies"]["moon"]["sign"],
        "asc_sign": angles["asc"]["sign"] if angles else "",
        "time_certain": is_time_certain(uncertainty),
    }


def compute_natal_fields(person: Person) -> dict:
    result = engine.compute_natal(
        get_provider(),
        person.birth_utc,
        float(person.latitude),
        float(person.longitude),
        house_system=HOUSE_SYSTEM,
        node_mode=NODE_MODE,
        time_known=time_known(person),
    )
    return natal_fields(result, compute_uncertainty(person))


@transaction.atomic
def ensure_natal(person: Person, *, force: bool = False) -> tuple[PersonNatal, bool]:
    """The person's natal chart, computed now if missing or made from different input. (natal, changed)."""
    natal = PersonNatal.objects.select_for_update().filter(person=person).first()
    if natal is not None and not force and natal.input_hash == expected_hash(person):
        return natal, False
    fields = compute_natal_fields(person)
    if natal is None:
        return PersonNatal.objects.create(person=person, **fields), True
    for name, value in fields.items():
        setattr(natal, name, value)
    natal.save()
    return natal, True


# --- charts ----------------------------------------------------------------------


def create_natal(request, entry: PersonEntry) -> Chart:
    # begin_chart() runs *outside* the transaction so a policy denial's log entry is not rolled back.
    owner = begin_chart(request, MODULE, NATAL)
    with transaction.atomic():
        person = person_from_entry(owner, entry, request)
        natal, _ = ensure_natal(person)
        role = entry.role or (Role.SELF if person.is_self else Role.OTHER)
        return save_chart(
            request,
            owner,
            module=MODULE,
            kind=NATAL,
            title=person.name,
            members=[MemberSpec(person, role)],
            engine_version=natal.engine_version,
            input_hash=natal.input_hash,
        )


def chart_natal(chart: Chart):
    """``(member, natal)`` for a natal chart, computing the natal chart if it is missing."""
    member = chart.members.select_related("person").order_by("order").first()
    return member, ensure_natal(member.person)[0]


def refresh_chart(chart: Chart) -> bool:
    """Registry hook: bring a chart made by an older engine (or from edited birth data) up to date."""
    member = chart.members.select_related("person").order_by("order").first()
    if member is None:
        return False
    natal, person_changed = ensure_natal(member.person)
    if chart.input_hash == natal.input_hash:
        return person_changed
    chart.input_hash, chart.engine_version = natal.input_hash, natal.engine_version
    chart.computed_at = timezone.now()
    chart.save(update_fields=["input_hash", "engine_version", "computed_at", "updated_at"])
    return True


def refresh_person(person: Person, reason: str = "edit") -> bool:
    """Registry hook: recompute a person's natal chart after their birth data was edited.

    People who never had an astrology chart are left alone; theirs is computed on first view.
    """
    if not PersonNatal.objects.filter(person=person).exists():
        return False
    with transaction.atomic():
        _natal, changed = ensure_natal(person)
    return changed


def person_summaries(people: Sequence[Person]) -> dict[int, str]:
    """Registry hook: "Güneş Oğlak · Ay Başak · Yükselen İkizler" per person (one query)."""
    rows = PersonNatal.objects.filter(person__in=list(people)).values_list(
        "person_id", "sun_sign", "moon_sign", "asc_sign"
    )
    out = {}
    for pk, sun, moon, asc in rows:
        parts = [f"{L.BODIES['sun']} {L.label(L.SIGNS, sun)}", f"{L.BODIES['moon']} {L.label(L.SIGNS, moon)}"]
        if asc:
            parts.append(f"{L.ANGLES['asc']} {L.label(L.SIGNS, asc)}")
        out[pk] = " · ".join(parts)
    return out


def export_person(person: Person) -> dict:
    """Registry hook: this module's data about a person, for the owner's data export."""
    natal = PersonNatal.objects.filter(person=person).first()
    if natal is None:
        return {}
    r = natal.result
    return {
        "engine_version": natal.engine_version,
        "birth_utc": natal.birth_utc.isoformat(),
        "house_system": natal.house_system_used or natal.house_system,
        "node_mode": natal.node_mode,
        "bodies": {
            key: {k: b[k] for k in ("lon", "sign", "degree", "house", "retrograde")}
            for key, b in r["bodies"].items()
        },
        "angles": r["angles"],
        "house_cusps": [c["lon"] for c in r["houses"]["cusps"]] if r["houses"] else None,
        "aspects": r["aspects"],
    }
