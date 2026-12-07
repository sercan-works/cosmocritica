"""Hard deletion of people and charts past their retention period.

* :func:`purge_deleted` — rows soft-deleted (``deleted_at``) more than N days ago.
* :func:`purge_unclaimed` — anonymous rows (no owner) whose visitor has not been seen for N days.

Charts go first (members cascade with them), then people: ``ChartMember.person`` is
RESTRICT, so a person still in a surviving chart is kept and counted as skipped. People
go before their visitors (see ``activity.retention``) because a person must keep an owner
or a visitor. Activity rows that pointed at a removed row keep the event but lose their
details (names, titles).
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from cosmocritica.activity.models import ActivityLog

from .models import Chart, Person

BATCH = 500


def retention_days(kind: str) -> int:
    return settings.COSMO_RETENTION_DAYS[kind]


def _purge(charts, people, *, dry_run: bool) -> dict:
    chart_ids = list(charts.values_list("pk", flat=True))
    # People still in a chart that is not being purged stay.
    person_ids = list(
        people.exclude(memberships__chart__in=Chart.objects.exclude(pk__in=chart_ids)).values_list(
            "pk", flat=True
        )
    )
    result = {
        "charts": len(chart_ids),
        "people": len(person_ids),
        "skipped_people": people.count() - len(person_ids),
    }
    if dry_run:
        return result
    for start in range(0, len(chart_ids), BATCH):
        ids = chart_ids[start : start + BATCH]
        with transaction.atomic():
            ActivityLog.objects.filter(chart_id__in=ids).exclude(metadata={}).update(metadata={})
            Chart.objects.filter(pk__in=ids).delete()
    for start in range(0, len(person_ids), BATCH):
        ids = person_ids[start : start + BATCH]
        with transaction.atomic():
            ActivityLog.objects.filter(person_id__in=ids).exclude(metadata={}).update(metadata={})
            Person.objects.filter(pk__in=ids).delete()
    return result


def purge_deleted(days: int | None = None, *, dry_run: bool = False, now=None) -> dict:
    cutoff = (now or timezone.now()) - timedelta(days=retention_days("deleted") if days is None else days)
    return _purge(
        Chart.objects.filter(deleted_at__lt=cutoff),
        Person.objects.filter(deleted_at__lt=cutoff),
        dry_run=dry_run,
    )


def purge_unclaimed(days: int | None = None, *, dry_run: bool = False, now=None) -> dict:
    cutoff = (now or timezone.now()) - timedelta(days=retention_days("unclaimed") if days is None else days)
    stale = Q(owner__isnull=True) & (Q(visitor__isnull=True) | Q(visitor__last_seen_at__lt=cutoff))
    return _purge(Chart.objects.filter(stale), Person.objects.filter(stale), dry_run=dry_run)
