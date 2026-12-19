"""Creating, deduplicating, claiming and refreshing people and charts.

Module services (e.g. Human Design) use these in a fixed order::

    owner = begin_chart(request, "humandesign", "personal")     # policy check, before any work
    person, _ = upsert_person(owner, birth_data, request=request)
    ...module computes its results...
    chart = save_chart(request, owner, module=..., kind=..., title=..., members=[MemberSpec(person)])
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.utils import timezone

from cosmocritica.activity.events import bump, log_event
from cosmocritica.activity.models import EventType, Visitor
from cosmocritica.activity.visitors import ensure_visitor, get_visitor, issue
from cosmocritica.astro.timeutil import Resolution, resolve_local
from cosmocritica.core.ip import get_client_ip
from cosmocritica.core.modules import is_enabled
from cosmocritica.core.policy import Decision, PolicyDenied, enforce
from cosmocritica.core.registry import ChartKind, registry
from cosmocritica.legal.models import ConsentSource, DocumentKind
from cosmocritica.legal.services import record_consent

from .models import Chart, ChartMember, Person, Role, TimeAccuracy, Visibility

UNKNOWN_TIME_NOON = time(12, 0)
#: An "approximate" time without a stated window is taken as ±1 hour.
DEFAULT_WINDOW_MINUTES = 60


@dataclass(frozen=True)
class BirthData:
    """Validated form input for one person (module-independent)."""

    name: str
    birth_date: date
    birth_time: time | None
    place_label: str
    latitude: Decimal | float
    longitude: Decimal | float
    tz_name: str
    country_code: str = ""
    city_id: int | None = None
    time_accuracy: str = TimeAccuracy.EXACT
    time_window_minutes: int = 0
    tz_override_minutes: int | None = None
    fold: int | None = None
    gender: str = ""
    is_self: bool = False

    @property
    def time_known(self) -> bool:
        return self.birth_time is not None and self.time_accuracy != TimeAccuracy.UNKNOWN

    @property
    def effective_time(self) -> time:
        """Unknown birth time → local noon (results are then shown as a range)."""
        return self.birth_time if self.time_known else UNKNOWN_TIME_NOON

    def resolve(self) -> Resolution:
        """Local wall time → UTC. Raises AmbiguousTimeError / NonexistentTimeError for forms to show."""
        return resolve_local(
            self.birth_date,
            self.effective_time,
            self.tz_name,
            fold=self.fold,
            longitude=float(self.longitude),
            manual_offset_minutes=self.tz_override_minutes,
        )

    def fingerprint(self) -> str:
        parts = [
            " ".join(self.name.split()).casefold(),
            self.birth_date.isoformat(),
            self.birth_time.isoformat("minutes") if self.time_known else "unknown",
            f"{float(self.latitude):.4f}",
            f"{float(self.longitude):.4f}",
            self.tz_name,
            "" if self.tz_override_minutes is None else str(self.tz_override_minutes),
            "" if self.fold is None else str(self.fold),
        ]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()


@dataclass(frozen=True)
class Owner:
    """Who new rows belong to: the account if signed in, and always the browser."""

    user: object | None
    visitor: Visitor | None

    @classmethod
    def from_request(cls, request) -> Owner:
        user = request.user if request.user.is_authenticated else None
        return cls(user=user, visitor=ensure_visitor(request))

    @property
    def fields(self) -> dict:
        return {"owner": self.user, "visitor": self.visitor}

    def scope(self, queryset):
        if self.user is not None:
            return queryset.filter(owner=self.user)
        return queryset.filter(owner__isnull=True, visitor=self.visitor)


@dataclass(frozen=True)
class MemberSpec:
    person: Person
    role: str = Role.SELF
    label: str = ""


@dataclass(frozen=True)
class PersonEntry:
    """One person as a chart form produced it: a saved person, or new birth data."""

    saved: Person | None = None
    data: BirthData | None = None
    resolution: Resolution | None = None
    role: str = ""
    label: str = ""


def get_kind(module: str, kind: str) -> ChartKind:
    chart_kind = registry.kind(module, kind)
    if chart_kind is None or not is_enabled(module):
        raise Http404
    return chart_kind


def begin_chart(request, module: str, kind: str) -> Owner:
    """Gate a chart creation: registry + module switch + access policy. Call before computing."""
    get_kind(module, kind)
    enforce(request, "chart.create", module=module, kind=kind)
    owner = Owner.from_request(request)
    if owner.user is None and owner.visitor is None:  # no cookie identity (e.g. automated client)
        raise PolicyDenied(Decision(False, "no_identity", "", 403))
    return owner


def birth_fields(data: BirthData, res: Resolution) -> dict:
    """Person columns derived from validated birth data and its UTC resolution."""
    return {
        "name": data.name.strip(),
        "is_self": data.is_self,
        "gender": data.gender,
        "birth_date": data.birth_date,
        "birth_time": data.birth_time if data.time_known else None,
        "time_accuracy": data.time_accuracy if data.time_known else TimeAccuracy.UNKNOWN,
        "time_window_minutes": data.time_window_minutes,
        "city_id": data.city_id,
        "place_label": data.place_label,
        "country_code": data.country_code,
        "latitude": Decimal(str(data.latitude)).quantize(Decimal("0.000001")),
        "longitude": Decimal(str(data.longitude)).quantize(Decimal("0.000001")),
        "tz_name": data.tz_name,
        "tz_override_minutes": data.tz_override_minutes,
        "fold": res.fold,
        "birth_utc": res.utc,
        "utc_offset_minutes": res.offset_minutes,
        "local_time_status": str(res.status),
        "tzdb_version": res.tzdb_version,
        "fingerprint": data.fingerprint(),
    }


def upsert_person(
    owner: Owner, data: BirthData, *, request=None, resolution: Resolution | None = None
) -> tuple[Person, bool]:
    """Reuse the owner's existing row for identical birth data instead of duplicating it."""
    fingerprint = data.fingerprint()
    existing = owner.scope(Person.objects.alive()).filter(fingerprint=fingerprint).first()
    if existing is not None:
        return existing, False
    person = Person.objects.create(
        **owner.fields,
        **birth_fields(data, resolution or data.resolve()),
        created_ip=get_client_ip(request) if request is not None else None,
        created_user_agent=request.META.get("HTTP_USER_AGENT", "")[:512] if request is not None else "",
    )
    return person, True


def person_from_entry(owner: Owner, entry: PersonEntry, request) -> Person:
    """The saved person a form picked, or the owner's row for the new birth data."""
    if entry.saved is not None:
        return entry.saved
    assert entry.data is not None
    person, _created = upsert_person(owner, entry.data, request=request, resolution=entry.resolution)
    return person


def birth_window(person: Person) -> tuple[datetime, datetime] | None:
    """UTC range of possible birth instants, or None when the time is exact."""
    if person.time_accuracy == TimeAccuracy.UNKNOWN:
        # The stored instant is local noon: the whole local day around it.
        return person.birth_utc - timedelta(hours=12), person.birth_utc + timedelta(hours=12) - timedelta(
            minutes=1
        )
    if person.time_accuracy == TimeAccuracy.APPROX:
        window = timedelta(minutes=person.time_window_minutes or DEFAULT_WINDOW_MINUTES)
        return person.birth_utc - window, person.birth_utc + window
    return None


#: Inputs a person can change, as logged (values are never logged).
EDITABLE_INPUTS = (
    "name",
    "is_self",
    "gender",
    "birth_date",
    "birth_time",
    "time_accuracy",
    "time_window_minutes",
    "place_label",
    "tz_override_minutes",
    "fold",
)


@dataclass(frozen=True)
class PersonUpdate:
    changed: tuple[str, ...]  # editable inputs that changed
    moment_changed: bool  # the resolved birth instant (or place) moved: results were recomputed
    modules_changed: tuple[str, ...]  # modules whose stored results changed

    @property
    def any(self) -> bool:
        return bool(self.changed or self.moment_changed)


def update_person(
    request, person: Person, data: BirthData, resolution: Resolution | None = None
) -> PersonUpdate:
    """Apply edited birth data, let every module recompute, and refresh the person's charts."""
    fields = birth_fields(data, resolution or data.resolve())
    diff = {k for k, v in fields.items() if getattr(person, k) != v}
    if not diff - {"tzdb_version"}:  # a newer tz database alone is not an edit
        return PersonUpdate((), False, ())
    moment_changed = bool(diff & {"birth_utc", "latitude", "longitude"})
    old_name = person.name
    with transaction.atomic():
        for name, value in fields.items():
            setattr(person, name, value)
        person.save()
        charts = list(Chart.objects.alive().filter(members__person=person).distinct())
        if "name" in diff:
            # A one-person chart is titled after its person; group titles were chosen at creation.
            for chart in charts:
                if chart.title == old_name and chart.members.count() == 1:
                    chart.title = person.name[:200]
                    chart.save(update_fields=["title", "updated_at"])
        modules_changed = tuple(
            d.slug
            for d in registry.all()
            if d.person_refresher is not None and d.person_refresher(person, "edit")
        )
    changed = tuple(k for k in EDITABLE_INPUTS if k in diff)
    log_event(
        request,
        EventType.PERSON_UPDATED,
        person=person,
        object_type="person",
        object_key=str(person.public_id),
        metadata={
            "fields": list(changed),
            "moment_changed": moment_changed,
            "modules": list(modules_changed),
        },
    )
    for chart in charts:
        ensure_fresh(request, chart)
    return PersonUpdate(changed, moment_changed, modules_changed)


def person_charts(person: Person):
    return Chart.objects.alive().filter(members__person=person).distinct()


def soft_delete_person(request, person: Person) -> int:
    """Delete a person together with every chart they appear in. Returns the number of charts."""
    charts = list(person_charts(person))
    with transaction.atomic():
        for chart in charts:
            soft_delete_chart(request, chart)
        person.deleted_at = timezone.now()
        person.save(update_fields=["deleted_at", "updated_at"])
        log_event(
            request,
            EventType.PERSON_DELETED,
            person=person,
            object_type="person",
            object_key=str(person.public_id),
            metadata={"charts": len(charts)},
        )
    return len(charts)


@transaction.atomic
def save_chart(
    request,
    owner: Owner,
    *,
    module: str,
    kind: str,
    title: str,
    members: Sequence[MemberSpec],
    options: dict | None = None,
    result: dict | None = None,
    engine_version: str = "",
    input_hash: str = "",
) -> Chart:
    chart_kind = get_kind(module, kind)
    if not chart_kind.min_people <= len(members) <= chart_kind.max_people:
        raise ValueError(
            f"{chart_kind.id} needs {chart_kind.min_people}–{chart_kind.max_people} people, got {len(members)}"
        )
    if len({m.person.pk for m in members}) != len(members):
        raise ValueError("The same person appears twice in one chart")
    now = timezone.now()
    chart = Chart.objects.create(
        **owner.fields,
        module=module,
        kind=kind,
        title=title[:200],
        options=options or {},
        result=result or {},
        engine_version=engine_version,
        input_hash=input_hash,
        created_ip=get_client_ip(request),
        computed_at=now,
    )
    ChartMember.objects.bulk_create(
        ChartMember(chart=chart, person=m.person, role=m.role, label=m.label[:60], order=i)
        for i, m in enumerate(members)
    )
    bump(owner.visitor, "charts_created")
    log_event(
        request,
        EventType.CHART_CREATED,
        chart=chart,
        person=members[0].person if len(members) == 1 else None,
        object_type=chart_kind.id,
        object_key=str(chart.public_id),
        metadata={
            "title": chart.title,
            "members": [
                {"person": str(m.person.public_id), "name": m.person.name, "role": m.role} for m in members
            ],
        },
    )
    return chart


def ensure_fresh(request, chart: Chart) -> bool:
    """Let the chart's module recompute results made by an older engine. True if anything changed."""
    descriptor = registry.get(chart.module)
    if descriptor is None or descriptor.refresh is None:
        return False
    changed = bool(descriptor.refresh(chart))
    if changed:
        log_event(
            request,
            EventType.CHART_RECOMPUTED,
            chart=chart,
            object_type=f"{chart.module}.{chart.kind}",
            object_key=str(chart.public_id),
            metadata={"engine_version": chart.engine_version},
            meaningful=False,
        )
    return changed


def record_view(request, chart: Chart) -> None:
    """Count the view and log it in place of the generic page view (one log row per request)."""
    Chart.objects.filter(pk=chart.pk).update(view_count=F("view_count") + 1, last_viewed_at=timezone.now())
    log_event(
        request,
        EventType.CHART_VIEWED,
        chart=chart,
        object_type=f"{chart.module}.{chart.kind}",
        object_key=str(chart.public_id),
        metadata={"own": chart.visitor_id == getattr(request, "visitor_id", None)},
        meaningful=False,
    )
    request.activity_logged = True


def soft_delete_chart(request, chart: Chart) -> None:
    chart.deleted_at = timezone.now()
    chart.save(update_fields=["deleted_at", "updated_at"])
    log_event(
        request,
        EventType.CHART_DELETED,
        chart=chart,
        object_type=f"{chart.module}.{chart.kind}",
        object_key=str(chart.public_id),
        metadata={"title": chart.title},
    )


def set_visibility(request, chart: Chart, visibility: str) -> None:
    if visibility not in Visibility.values or visibility == chart.visibility:
        return
    chart.visibility = visibility
    chart.save(update_fields=["visibility", "updated_at"])
    log_event(
        request,
        EventType.CHART_SHARED,
        chart=chart,
        object_type=f"{chart.module}.{chart.kind}",
        object_key=str(chart.public_id),
        metadata={"visibility": visibility},
    )


@dataclass(frozen=True)
class ClaimResult:
    people: int
    charts: int
    new_identity: bool


def _attach(visitor: Visitor, user) -> tuple[int, int]:
    people = Person.objects.filter(visitor=visitor, owner__isnull=True, deleted_at__isnull=True).update(
        owner=user
    )
    charts = Chart.objects.filter(visitor=visitor, owner__isnull=True, deleted_at__isnull=True).update(
        owner=user
    )
    return people, charts


@transaction.atomic
def claim_for_user(request, user) -> ClaimResult:
    """On login/signup, move this browser's anonymous people & charts into the account.

    If the browser's identity already belongs to *another* account (shared device),
    that account keeps what was made under it and this login starts a fresh identity.
    """
    if not hasattr(request, "is_bot") or request.is_bot:
        # Bots, and synthetic requests that never passed VisitorMiddleware (e.g. Client.force_login).
        return ClaimResult(0, 0, False)
    if getattr(request, "visitor_id", None) is None:
        issue(request)
    visitor = get_visitor(request)
    new_identity = False
    if visitor is not None and visitor.user_id not in (None, user.pk):
        previous_owner = visitor.user
        _attach(visitor, previous_owner)
        issue(request)
        visitor = None
        new_identity = True
    if visitor is None:
        visitor = ensure_visitor(request)
    if visitor is None:
        return ClaimResult(0, 0, new_identity)
    if visitor.user_id is None:
        Visitor.objects.filter(pk=visitor.pk).update(user=user)
        visitor.user = user
    people, charts = _attach(visitor, user)
    return ClaimResult(people, charts, new_identity)


def rotate_identity(request) -> None:
    """After logout the browser gets a new, anonymous identity."""
    if not getattr(request, "is_bot", False):
        issue(request)


def record_group_consent(request, chart: Chart, people: int) -> None:
    """The submitter declared they may enter these people's data (KVKK); keep proof per chart."""
    record_consent(
        request,
        DocumentKind.THIRD_PARTY,
        source=ConsentSource.CHART_FORM,
        metadata={"chart": str(chart.public_id), "kind": f"{chart.module}.{chart.kind}", "people": people},
    )
