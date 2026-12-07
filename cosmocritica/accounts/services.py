"""The account owner's rights over their data: export everything, delete everything.

KVKK art. 11 gives people the right to learn what is processed about them and to
have it erased. The export is one JSON document. Deletion removes the account,
its people (with every module's results) and charts. The activity log rows stay,
because they are needed as security and traffic records, but they lose the link
to the user and the free-text details that could identify them.
"""

from __future__ import annotations

from django.contrib.auth import logout
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart, Person
from cosmocritica.core.registry import registry
from cosmocritica.legal.models import ConsentRecord

from .models import User

EXPORT_FORMAT = "cosmocritica-export/1"
EXPORT_ACTIVITY_LIMIT = 5000


def _iso(value):
    return value.isoformat() if value is not None else None


def _person(person: Person) -> dict:
    modules = {}
    for descriptor in registry.all():
        if descriptor.exporter is not None:
            data = descriptor.exporter(person)
            if data:
                modules[descriptor.slug] = data
    return {
        "id": str(person.public_id),
        "name": person.name,
        "is_self": person.is_self,
        "gender": person.gender,
        "birth_date": _iso(person.birth_date),
        "birth_time": _iso(person.birth_time),
        "time_accuracy": person.time_accuracy,
        "time_window_minutes": person.time_window_minutes,
        "place": person.place_label,
        "country_code": person.country_code,
        "latitude": float(person.latitude),
        "longitude": float(person.longitude),
        "timezone": person.tz_name,
        "manual_utc_offset_minutes": person.tz_override_minutes,
        "fold": person.fold,
        "birth_utc": _iso(person.birth_utc),
        "utc_offset_minutes": person.utc_offset_minutes,
        "local_time_status": person.local_time_status,
        "tzdb_version": person.tzdb_version,
        "created_at": _iso(person.created_at),
        "updated_at": _iso(person.updated_at),
        "deleted_at": _iso(person.deleted_at),
        "modules": modules,
    }


def _chart(chart: Chart) -> dict:
    return {
        "id": str(chart.public_id),
        "module": chart.module,
        "kind": chart.kind,
        "title": chart.title,
        "visibility": chart.visibility,
        "members": [
            {"person": str(m.person.public_id), "role": m.role, "label": m.label} for m in chart.members.all()
        ],
        "engine_version": chart.engine_version,
        "result": chart.result,
        "view_count": chart.view_count,
        "created_at": _iso(chart.created_at),
        "last_viewed_at": _iso(chart.last_viewed_at),
        "deleted_at": _iso(chart.deleted_at),
    }


def export_user_data(user: User) -> dict:
    """Everything stored about the account, including soft-deleted rows not yet purged."""
    people = Person.objects.filter(owner=user).order_by("created_at")
    charts = Chart.objects.filter(owner=user).prefetch_related("members__person").order_by("created_at")
    consents = ConsentRecord.objects.filter(user=user).select_related("document").order_by("created_at")
    activity = list(
        ActivityLog.objects.filter(user=user)
        .order_by("-created_at")
        .values("created_at", "event", "path", "ip", "user_agent", "object_type", "object_key")[
            : EXPORT_ACTIVITY_LIMIT + 1
        ]
    )
    return {
        "format": EXPORT_FORMAT,
        "generated_at": timezone.now().isoformat(),
        "account": {
            "email": user.email,
            "display_name": user.display_name,
            "date_joined": _iso(user.date_joined),
            "last_login": _iso(user.last_login),
            "preferred_language": user.preferred_language,
            "marketing_opt_in": user.marketing_opt_in,
            "email_addresses": [
                {"email": e.email, "verified": e.verified, "primary": e.primary}
                for e in user.emailaddress_set.all()
            ],
        },
        "people": [_person(p) for p in people],
        "charts": [_chart(c) for c in charts],
        "consents": [
            {
                "document": c.get_kind_display(),
                "kind": c.kind,
                "version": c.document.version,
                "granted": c.granted,
                "source": c.source,
                "at": _iso(c.created_at),
                "ip": c.ip,
            }
            for c in consents
        ],
        "devices": [
            {
                "first_seen": _iso(v.created_at),
                "last_seen": _iso(v.last_seen_at),
                "device": v.device,
                "browser": v.browser,
                "os": v.os,
                "first_ip": v.first_ip,
                "last_ip": v.last_ip,
            }
            for v in user.visitors.order_by("created_at")
        ],
        "activity": [
            {**row, "created_at": _iso(row["created_at"])} for row in activity[:EXPORT_ACTIVITY_LIMIT]
        ],
        "activity_truncated": len(activity) > EXPORT_ACTIVITY_LIMIT,
    }


@transaction.atomic
def delete_account(request, user: User) -> dict:
    """Erase the account and everything it owns; sign the browser out. Returns counts."""
    people_ids = list(Person.objects.filter(owner=user).values_list("pk", flat=True))
    chart_ids = list(Chart.objects.filter(owner=user).values_list("pk", flat=True))
    # Kept log rows must not keep names, titles or the e-mail address in their details.
    ActivityLog.objects.filter(
        Q(user=user)
        | Q(person_id__in=people_ids)
        | Q(chart_id__in=chart_ids)
        | Q(event=EventType.LOGIN_FAILED, metadata__email=user.email)
    ).update(metadata={})
    counts = {"people": len(people_ids), "charts": len(chart_ids)}
    log_event(request, EventType.ACCOUNT_DELETED, user=user, metadata=counts)
    logout(request)
    user.delete()
    return counts
