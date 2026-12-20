"""Western astrology on top of the platform's people & charts.

* :func:`ensure_natal` — compute (or reuse) a person's stored natal chart.
* :func:`create_natal` / :func:`create_synastry` — the chart kinds; each runs the
  platform order (policy → people → compute → save).
* :func:`open_transits` — the "transits" entry: the person's natal chart (reused
  when the owner already has one), whose page has a transit view.
* :func:`transits_for` — transits at a moment and the slow-planet timeline.
* :func:`parse_calendar` / :func:`calendar_sky` — the transit calendar: which month and
  day to show, and the fast transits and sky events of its weeks.
* :func:`refresh_chart` / :func:`refresh_person` / :func:`person_summaries` /
  :func:`export_person` — hooks the registry calls.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from cosmocritica.astro.houses import DEFAULT_SYSTEM
from cosmocritica.astro.provider import NodeMode
from cosmocritica.charts.models import Chart, Person, Role, TimeAccuracy
from cosmocritica.charts.services import (
    MemberSpec,
    Owner,
    PersonEntry,
    begin_chart,
    birth_window,
    person_from_entry,
    record_group_consent,
    save_chart,
)
from cosmocritica.core.ephemeris import get_provider

from . import engine
from . import labels as L
from .engine.daily import daily_sky, day_scores
from .engine.synastry import compute_synastry
from .engine.transits import compute_transits, transit_timeline
from .engine.uncertainty import scan_window
from .models import PersonNatal

MODULE = "astrology"
NATAL, SYNASTRY = "natal", "synastry"
#: A chooser entry, not a stored kind: it opens a natal chart's transit view.
TRANSIT = "transit"
#: Transit dates we accept (the timeline runs a year past the chosen day).
TRANSIT_RANGE = (date(1900, 1, 1), date(2099, 12, 31))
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


def _save_natal(request, owner: Owner, person: Person, role: str = "") -> Chart:
    natal, _ = ensure_natal(person)
    return save_chart(
        request,
        owner,
        module=MODULE,
        kind=NATAL,
        title=person.name,
        members=[MemberSpec(person, role or (Role.SELF if person.is_self else Role.OTHER))],
        engine_version=natal.engine_version,
        input_hash=natal.input_hash,
    )


# begin_chart() runs *outside* the transaction so a policy denial's log entry is not rolled back.


def create_natal(request, entry: PersonEntry) -> Chart:
    owner = begin_chart(request, MODULE, NATAL)
    with transaction.atomic():
        return _save_natal(request, owner, person_from_entry(owner, entry, request), entry.role)


def open_transits(request, entry: PersonEntry) -> Chart:
    """The owner's natal chart for this person (new only if there is none) — its page shows transits."""
    owner = begin_chart(request, MODULE, NATAL)
    with transaction.atomic():
        person = person_from_entry(owner, entry, request)
        existing = (
            owner.scope(Chart.objects.alive())
            .filter(module=MODULE, kind=NATAL, members__person=person)
            .order_by("-created_at")
            .first()
        )
        return existing or _save_natal(request, owner, person, entry.role)


def synastry_hash(natals: Sequence[PersonNatal]) -> str:
    payload = "|".join(n.input_hash for n in natals) + f"|{engine.ENGINE_VERSION.rsplit('.', 1)[0]}"
    return hashlib.sha256(payload.encode()).hexdigest()


def compute_synastry_result(natals: Sequence[PersonNatal]) -> dict:
    return compute_synastry(natals[0].result, natals[1].result)


def create_synastry(request, entries: Sequence[PersonEntry]) -> Chart:
    owner = begin_chart(request, MODULE, SYNASTRY)
    with transaction.atomic():
        people = [person_from_entry(owner, e, request) for e in entries]
        natals = [ensure_natal(p)[0] for p in people]
        result = compute_synastry_result(natals)
        chart = save_chart(
            request,
            owner,
            module=MODULE,
            kind=SYNASTRY,
            title=" & ".join(p.name.strip() for p in people),
            members=[
                MemberSpec(p, e.role or Role.PARTNER, e.label) for p, e in zip(people, entries, strict=True)
            ],
            result=result,
            engine_version=result["engine_version"],
            input_hash=synastry_hash(natals),
        )
        record_group_consent(request, chart, len(people))
        return chart


def chart_natals(chart: Chart) -> list[tuple[object, PersonNatal]]:
    """``[(member, natal), …]`` in member order, computing any missing natal chart."""
    members = list(chart.members.select_related("person").order_by("order"))
    return [(m, ensure_natal(m.person)[0]) for m in members]


def chart_natal(chart: Chart):
    """``(member, natal)`` for a natal chart, computing the natal chart if it is missing."""
    return chart_natals(chart)[0]


def refresh_chart(chart: Chart) -> bool:
    """Registry hook: bring a chart made by an older engine (or from edited birth data) up to date."""
    members = list(chart.members.select_related("person").order_by("order"))
    if not members:
        return False
    results = [ensure_natal(m.person) for m in members]
    natals = [natal for natal, _changed in results]
    person_changed = any(changed for _natal, changed in results)
    if chart.kind == SYNASTRY:
        expected = synastry_hash(natals)
        if chart.input_hash == expected and chart.result and not person_changed:
            return False
        chart.result = compute_synastry_result(natals)
        chart.input_hash, chart.engine_version = expected, chart.result["engine_version"]
        chart.computed_at = timezone.now()
        chart.save(update_fields=["result", "input_hash", "engine_version", "computed_at", "updated_at"])
        return True
    natal = natals[0]
    if chart.input_hash == natal.input_hash:
        return person_changed
    chart.input_hash, chart.engine_version = natal.input_hash, natal.engine_version
    chart.computed_at = timezone.now()
    chart.save(update_fields=["input_hash", "engine_version", "computed_at", "updated_at"])
    return True


# --- transits --------------------------------------------------------------------


def parse_transit_day(value: str | None) -> date | None:
    """``YYYY-MM-DD`` within :data:`TRANSIT_RANGE`, else None (meaning: today)."""
    try:
        day = date.fromisoformat((value or "").strip())
    except ValueError:
        return None
    return day if TRANSIT_RANGE[0] <= day <= TRANSIT_RANGE[1] else None


def transit_moment(day: date | None) -> datetime:
    """Now for today (to the minute), else noon of that day in the site's time zone."""
    if day is None or day == timezone.localdate():
        return timezone.now().replace(second=0, microsecond=0)
    return datetime.combine(day, time(12), tzinfo=timezone.get_current_timezone())


def transits_for(natal: PersonNatal, at: datetime) -> dict:
    provider = get_provider()
    return {
        "at": at,
        "transits": compute_transits(provider, natal.result, at, node_mode=NODE_MODE),
        "timeline": transit_timeline(provider, natal.result, at, node_mode=NODE_MODE),
    }


# --- transit calendar ------------------------------------------------------------


def parse_calendar(value: str | None) -> tuple[date, date, bool]:
    """``(first of the month, chosen day, invalid)`` from ``YYYY-MM-DD``, ``YYYY-MM`` or nothing.

    A month alone chooses today when today is in it, else its first day. Anything else,
    or a date outside :data:`TRANSIT_RANGE`, falls back to today (``invalid`` tells when
    something was given but not understood).
    """
    raw = (value or "").strip()
    today = timezone.localdate()
    day = None
    try:
        if len(raw) == 7:
            month = date.fromisoformat(f"{raw}-01")
            day = today if (today.year, today.month) == (month.year, month.month) else month
        elif raw:
            day = date.fromisoformat(raw)
    except ValueError:
        day = None
    if day is None or not TRANSIT_RANGE[0] <= day <= TRANSIT_RANGE[1]:
        return today.replace(day=1), today, bool(raw)
    return day.replace(day=1), day, False


def day_boundaries(first: date, n_days: int) -> list[datetime]:
    """Local midnights (site time zone) from ``first`` through the day after the last."""
    tz = timezone.get_current_timezone()
    return [datetime.combine(first + timedelta(days=d), time(0), tzinfo=tz) for d in range(n_days + 1)]


def calendar_sky(natal: PersonNatal, first: date, n_days: int) -> dict:
    """Fast transits, the Moon and sky events for ``n_days`` local days, with each day's score."""
    sky = daily_sky(get_provider(), natal.result, day_boundaries(first, n_days))
    return {**sky, "first": first, "scores": day_scores(sky["transits"], sky["n_days"])}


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
