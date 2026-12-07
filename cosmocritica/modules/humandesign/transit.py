"""The sky right now, as a bodygraph state, shared by every visitor.

Computed once per 5-minute bucket and kept in the cache, so the hero and the
transit API cost one ephemeris lookup per bucket, not one per request.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from django.core.cache import cache
from django.utils import timezone

from cosmocritica.astro.bodies import HD_BODIES
from cosmocritica.core.ephemeris import get_provider

from .bodygraph.state import state_from_topology
from .engine import ENGINE_VERSION, compute_transit

BUCKET = timedelta(minutes=5)
#: How often an open page asks for a fresh sky (the API answers from the cache in between).
REFRESH_SECONDS = 600


def bucket_start(now: datetime) -> datetime:
    now = now.astimezone(UTC)
    minute = now.minute - now.minute % int(BUCKET.total_seconds() // 60)
    return now.replace(minute=minute, second=0, microsecond=0)


def current_transit(now: datetime | None = None) -> dict:
    start = bucket_start(now or timezone.now())
    key = f"hd:transit:{ENGINE_VERSION}:{start:%Y%m%d%H%M}"
    data = cache.get(key)
    if data is None:
        result = compute_transit(get_provider(), start)
        data = {
            "at_utc": start.isoformat(),
            "valid_until": (start + BUCKET).isoformat(),
            "etag": hashlib.sha256(key.encode()).hexdigest()[:20],
            "bodygraph": state_from_topology(result),
            "activations": [
                {"body": str(body), "gate": a["gate"], "line": a["line"]}
                for body in HD_BODIES
                for a in [result["activations"][str(body)]]
            ],
            "refresh_seconds": REFRESH_SECONDS,
        }
        cache.set(key, data, int(BUCKET.total_seconds() * 2))
    return data


def seconds_left(data: dict, now: datetime | None = None) -> int:
    until = datetime.fromisoformat(data["valid_until"])
    return max(0, int((until - (now or timezone.now())).total_seconds()))
