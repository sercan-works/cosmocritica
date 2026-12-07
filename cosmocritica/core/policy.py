"""Access policy: the single answer to "may this actor do this, now?".

Services (not views) call :func:`enforce` before doing work. The chain is set by
``COSMO_ACCESS_POLICY`` — today Block → RateLimit → Quota(allow-all). Paid plans,
daily quotas or a proof-of-work challenge slot in later as another policy class
without touching any caller: a :class:`Decision` already carries ``status``,
``retry_after`` and ``require_challenge``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache

from django.conf import settings
from django.core.cache import cache as django_cache
from django.core.signals import setting_changed
from django.dispatch import receiver
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

from .ip import get_client_ip
from .ratelimit import check_all


@dataclass(frozen=True)
class Actor:
    user: object | None
    visitor_id: object | None
    ip: str
    is_bot: bool
    request: object | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_request(cls, request) -> Actor:
        user = getattr(request, "user", None)
        return cls(
            user=user if user is not None and user.is_authenticated else None,
            visitor_id=getattr(request, "visitor_id", None),
            ip=get_client_ip(request),
            is_bot=getattr(request, "is_bot", False),
            request=request,
        )

    @property
    def key(self) -> str:
        """Stable identity for counters: account first, then browser, then IP."""
        if self.user is not None:
            return f"u:{self.user.pk}"
        if self.visitor_id is not None:
            return f"v:{self.visitor_id}"
        return f"ip:{self.ip}"


@dataclass(frozen=True)
class Decision:
    allowed: bool
    code: str = "ok"
    message: str = ""
    status: int = 200
    retry_after: int = 0
    require_challenge: bool = False

    @property
    def retry_after_minutes(self) -> int:
        return max(1, -(-self.retry_after // 60))


ALLOW = Decision(True)


class Policy:
    def check(self, actor: Actor, action: str, context: dict) -> Decision:  # pragma: no cover - interface
        return ALLOW


class AllowAll(Policy):
    pass


class BlockPolicy(Policy):
    """Owner-imposed blocks and anonymous automated clients."""

    def check(self, actor, action, context):
        if actor.user is not None and not actor.user.is_active:
            return Decision(False, "blocked", str(_("Bu işlem şu an kullanılamıyor.")), 403)
        if actor.user is None and actor.is_bot:
            return Decision(
                False, "bot", str(_("İsteğiniz otomatik bir istemciden geliyor gibi görünüyor.")), 403
            )
        if actor.request is not None:
            from cosmocritica.activity.visitors import get_visitor

            visitor = get_visitor(actor.request)
            if visitor is not None and visitor.is_blocked:
                return Decision(False, "blocked", str(_("Bu işlem şu an kullanılamıyor.")), 403)
        return ALLOW


class RateLimitPolicy(Policy):
    """Abuse protection: per-IP and per-identity windows from ``COSMO_RATE_LIMITS``."""

    def check(self, actor, action, context):
        rates = tuple(getattr(settings, "COSMO_RATE_LIMITS", {}).get(action, ()))
        if not rates or (actor.user is not None and actor.user.is_staff):
            return ALLOW
        keys = {f"ip:{actor.ip}", actor.key}
        for key in sorted(keys):
            result = check_all(action, key, rates)
            if not result.allowed:
                return Decision(
                    False,
                    "rate_limited",
                    str(_("Kısa sürede çok fazla istek gönderildi. Lütfen biraz sonra tekrar deneyin.")),
                    429,
                    retry_after=result.retry_after,
                )
        return ALLOW


class QuotaPolicy(AllowAll):
    """Product rules (free vs. member allowances). Allows everything until plans exist."""


class PolicyChain(Policy):
    def __init__(self, policies: list[Policy]) -> None:
        self.policies = policies

    def check(self, actor, action, context):
        for policy in self.policies:
            decision = policy.check(actor, action, context)
            if not decision.allowed:
                return decision
        return ALLOW


@cache
def get_policy() -> PolicyChain:
    paths = getattr(settings, "COSMO_ACCESS_POLICY", [])
    return PolicyChain([import_string(path)() for path in paths])


@receiver(setting_changed)
def _reset_policy(setting, **kwargs) -> None:
    if setting in {"COSMO_ACCESS_POLICY", "COSMO_RATE_LIMITS"}:
        get_policy.cache_clear()


class PolicyDenied(Exception):
    def __init__(self, decision: Decision) -> None:
        super().__init__(decision.code)
        self.decision = decision


def check(request, action: str, **context) -> Decision:
    """Evaluate the chain; denials are written to the activity log (once per window per actor)."""
    actor = Actor.from_request(request)
    decision = get_policy().check(actor, action, context)
    if not decision.allowed:
        _log_denial(request, actor, action, decision, context)
    return decision


def enforce(request, action: str, **context) -> None:
    decision = check(request, action, **context)
    if not decision.allowed:
        raise PolicyDenied(decision)


def _log_denial(request, actor: Actor, action: str, decision: Decision, context: dict) -> None:
    from cosmocritica.activity.events import log_event
    from cosmocritica.activity.models import EventType

    once_key = f"policy-log:{action}:{actor.key}:{decision.code}"
    if not django_cache.add(once_key, 1, timeout=max(60, decision.retry_after)):
        return
    event = EventType.RATE_LIMITED if decision.code == "rate_limited" else EventType.POLICY_DENIED
    log_event(
        request,
        event,
        object_type="action",
        object_key=action,
        status_code=decision.status,
        metadata={"code": decision.code, "retry_after": decision.retry_after, **_jsonable(context)},
    )


def _jsonable(context: dict) -> dict:
    return {k: v for k, v in context.items() if isinstance(v, str | int | float | bool | type(None))}


def wants_json(request) -> bool:
    return "application/json" in request.headers.get("Accept", "")


def denied_response(request, decision: Decision):
    """HTTP answer for a denial: JSON envelope for fetch(), a page otherwise."""
    if wants_json(request):
        response = JsonResponse(
            {
                "ok": False,
                "code": decision.code,
                "message": decision.message,
                "retry_after": decision.retry_after,
                "require_challenge": decision.require_challenge,
            },
            status=decision.status,
        )
    else:
        response = render(request, "core/denied.html", {"decision": decision}, status=decision.status)
    if decision.retry_after:
        response["Retry-After"] = str(decision.retry_after)
    return response
