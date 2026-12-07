"""Pruning the activity log and the visitors nobody needs any more."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import ActivityLog, Visitor

BATCH = 5000


def prune_activity(days: int | None = None, *, dry_run: bool = False, now=None) -> dict:
    """Delete log rows older than N days, then visitors last seen before that with nothing
    attached (no account, people or charts). Run ``purge_unclaimed`` first so stale
    anonymous people do not keep their visitor alive."""
    days = settings.COSMO_RETENTION_DAYS["activity"] if days is None else days
    cutoff = (now or timezone.now()) - timedelta(days=days)
    old_logs = ActivityLog.objects.filter(created_at__lt=cutoff)
    stale_visitors = Visitor.objects.filter(
        last_seen_at__lt=cutoff, user__isnull=True, people__isnull=True, charts__isnull=True
    )
    if dry_run:
        return {"activity": old_logs.count(), "visitors": stale_visitors.count()}
    deleted_logs = 0
    while ids := list(old_logs.values_list("pk", flat=True)[:BATCH]):
        deleted_logs += ActivityLog.objects.filter(pk__in=ids).delete()[0]
    deleted_visitors = 0
    while ids := list(stale_visitors.values_list("pk", flat=True)[:BATCH]):
        deleted_visitors += Visitor.objects.filter(pk__in=ids).delete()[0]
    return {"activity": deleted_logs, "visitors": deleted_visitors}
