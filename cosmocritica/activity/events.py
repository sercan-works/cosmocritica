"""The single way to write to the activity log."""

from __future__ import annotations

from django.db.models import F

from cosmocritica.core.ip import get_client_ip

from .models import ActivityLog, EventType, Visitor
from .visitors import ensure_visitor


def log_event(
    request,
    event: EventType | str,
    *,
    person=None,
    chart=None,
    object_type: str = "",
    object_key: str = "",
    metadata: dict | None = None,
    status_code: int | None = None,
    duration_ms: int | None = None,
    meaningful: bool = True,
    user=None,
) -> ActivityLog | None:
    """Record what a visitor did.

    ``meaningful`` events create the Visitor row if it doesn't exist yet; page
    views don't (they just carry the cookie id). Bots are never logged. ``user``
    overrides ``request.user`` (e.g. during signup, before the login happens).
    """
    if request is not None and getattr(request, "is_bot", False):
        return None
    visitor_id = None
    ip = ua = referrer = path = method = ""
    if request is not None:
        if meaningful:
            ensure_visitor(request)
        visitor_id = getattr(request, "visitor_id", None)
        if user is None and getattr(request, "user", None) is not None and request.user.is_authenticated:
            user = request.user
        ip = get_client_ip(request)
        ua = request.META.get("HTTP_USER_AGENT", "")[:512]
        referrer = request.META.get("HTTP_REFERER", "")[:500]
        path = request.get_full_path()[:500]
        method = request.method or ""
    return ActivityLog.objects.create(
        event=str(event),
        visitor_id=visitor_id,
        user=user,
        person=person,
        chart=chart,
        object_type=object_type,
        object_key=str(object_key)[:80],
        path=path,
        method=method,
        status_code=status_code,
        ip=ip or None,
        user_agent=ua,
        referrer=referrer,
        metadata=metadata or {},
        duration_ms=duration_ms,
    )


def bump(visitor: Visitor | None, field: str) -> None:
    if visitor is not None:
        Visitor.objects.filter(pk=visitor.pk).update(**{field: F(field) + 1})
