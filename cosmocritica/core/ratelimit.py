"""Fixed-window rate limiting on the shared cache (Valkey).

Separate from quotas: rate limits protect the service from abuse; quotas (later)
express product rules. Both are consulted through :mod:`cosmocritica.core.policy`.
"""

from __future__ import annotations

import functools
import time
from dataclasses import dataclass

from django.core.cache import cache
from django.http import JsonResponse

from .ip import get_client_ip

PERIODS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_rate(rate: str) -> tuple[int, int]:
    """'20/h' → (20, 3600)."""
    count, _, unit = rate.partition("/")
    return int(count), PERIODS[unit]


@dataclass(frozen=True, slots=True)
class RateResult:
    allowed: bool
    remaining: int
    retry_after: int


def hit(scope: str, key: str, rate: str) -> RateResult:
    limit, period = parse_rate(rate)
    now = int(time.time())
    window = now // period
    cache_key = f"rl:{scope}:{key}:{period}:{window}"
    cache.add(cache_key, 0, timeout=period + 5)
    try:
        count = cache.incr(cache_key)
    except ValueError:  # key evicted between add and incr
        cache.set(cache_key, 1, timeout=period + 5)
        count = 1
    retry = (window + 1) * period - now
    return RateResult(count <= limit, max(0, limit - count), retry if count > limit else 0)


def check_all(scope: str, key: str, rates: tuple[str, ...]) -> RateResult:
    worst = RateResult(True, 10**9, 0)
    for rate in rates:
        result = hit(scope, key, rate)
        if not result.allowed:
            return result
        if result.remaining < worst.remaining:
            worst = result
    return worst


def ratelimit_ip(scope: str, *rates: str):
    """View decorator: per-IP limit; answers 429 JSON when exceeded."""

    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            result = check_all(scope, get_client_ip(request), rates)
            if not result.allowed:
                response = JsonResponse(
                    {"ok": False, "code": "rate_limited", "retry_after": result.retry_after}, status=429
                )
                response["Retry-After"] = str(result.retry_after)
                return response
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
