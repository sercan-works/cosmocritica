"""Visitor identity: a signed, HttpOnly cookie holding a random UUID."""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.core import signing
from django.db import IntegrityError
from django.utils import timezone
from ua_parser import parse

from cosmocritica.core.ip import get_client_ip

from .bots import is_bot
from .models import Visitor

COOKIE = "cc_vid"
LANDING_COOKIE = "cc_land"
SALT = "cosmocritica.visitor"
MAX_AGE = 60 * 60 * 24 * 396  # ~13 months
LAST_SEEN_RESOLUTION = timedelta(minutes=5)
UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")


def _signer():
    return signing.get_cookie_signer(salt=SALT)


def read_cookie(request) -> uuid.UUID | None:
    raw = request.COOKIES.get(COOKIE)
    if not raw:
        return None
    try:
        return uuid.UUID(_signer().unsign(raw))
    except (signing.BadSignature, ValueError):
        return None  # forged or corrupted → treated as a new browser


def issue(request) -> uuid.UUID:
    """Start a fresh visitor identity (first visit, logout, shared-device login)."""
    request.visitor_id = uuid.uuid4()
    request._visitor_cache = None
    request._visitor_cookie_dirty = True
    return request.visitor_id


def get_visitor(request) -> Visitor | None:
    """The Visitor row for this browser, if one has been created."""
    if getattr(request, "_visitor_cache", None) is None and getattr(request, "visitor_id", None):
        request._visitor_cache = Visitor.objects.filter(pk=request.visitor_id).first() or False
    return request._visitor_cache or None


def ensure_visitor(request) -> Visitor | None:
    """Create the Visitor row on the first meaningful event. Bots never get one."""
    if getattr(request, "is_bot", False) or not getattr(request, "visitor_id", None):
        return None
    visitor = get_visitor(request)
    if visitor:
        return visitor
    ua = request.META.get("HTTP_USER_AGENT", "")[:512]
    parsed = parse(ua) if ua else None
    landing = _landing(request)
    ip = get_client_ip(request)
    try:
        visitor = Visitor.objects.create(
            id=request.visitor_id,
            first_ip=ip,
            last_ip=ip,
            user_agent=ua,
            device=(parsed.device.family if parsed and parsed.device else "")[:40],
            browser=(parsed.user_agent.family if parsed and parsed.user_agent else "")[:60],
            os=(parsed.os.family if parsed and parsed.os else "")[:60],
            referrer=landing.get("referrer", "")[:500],
            landing_path=landing.get("path", "")[:300],
            **{k: landing.get(k, "")[:100] for k in UTM_KEYS},
        )
    except IntegrityError:  # concurrent request created it
        visitor = Visitor.objects.get(pk=request.visitor_id)
    request._visitor_cache = visitor
    return visitor


def _landing(request) -> dict:
    raw = request.COOKIES.get(LANDING_COOKIE)
    if raw:
        try:
            return signing.loads(raw, salt=SALT)
        except signing.BadSignature:
            pass
    return landing_info(request)


def landing_info(request) -> dict:
    info = {"path": request.get_full_path()[:300], "referrer": request.META.get("HTTP_REFERER", "")[:500]}
    for key in UTM_KEYS:
        if request.GET.get(key):
            info[key] = request.GET[key][:100]
    return info


def record_page_view(request, visitor: Visitor) -> None:
    """One UPDATE: bump the page-view counter, refresh last-seen if it's stale."""
    from django.db.models import F

    fields: dict = {"page_views": F("page_views") + 1}
    now = timezone.now()
    if now - visitor.last_seen_at >= LAST_SEEN_RESOLUTION:
        fields |= {"last_seen_at": now, "last_ip": get_client_ip(request)}
        visitor.last_seen_at = now
    Visitor.objects.filter(pk=visitor.pk).update(**fields)


def set_cookies(request, response) -> None:
    if getattr(request, "_visitor_cookie_dirty", False):
        response.set_cookie(
            COOKIE,
            _signer().sign(str(request.visitor_id)),
            max_age=MAX_AGE,
            httponly=True,
            samesite="Lax",
            secure=request.is_secure(),
        )
        if getattr(request, "_visitor_new", False):
            response.set_cookie(
                LANDING_COOKIE,
                signing.dumps(landing_info(request), salt=SALT),
                max_age=60 * 60 * 24,
                httponly=True,
                samesite="Lax",
                secure=request.is_secure(),
            )


def classify(request) -> None:
    ua = request.META.get("HTTP_USER_AGENT", "")
    request.is_bot = is_bot(ua)
    request._visitor_cache = None
    request._visitor_cookie_dirty = False
    request._visitor_new = False
    request.visitor_id = read_cookie(request)
    if request.visitor_id is None and not request.is_bot:
        issue(request)
        request._visitor_new = True
