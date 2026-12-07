"""Machine endpoints (outside i18n URLs)."""

from __future__ import annotations

from django.http import HttpResponseNotModified, JsonResponse
from django.views.decorators.http import require_GET

from cosmocritica.core.ratelimit import ratelimit_ip

from ..transit import current_transit, seconds_left


@require_GET
@ratelimit_ip("hd-transit", "120/m")
def transit(request):
    """``GET /api/v1/hd/transit/`` — current sky; public, cacheable until the 5-minute bucket ends."""
    data = current_transit()
    etag = f'"{data["etag"]}"'
    max_age = max(30, seconds_left(data))
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponseNotModified()
    else:
        payload = {k: v for k, v in data.items() if k != "etag"}
        response = JsonResponse(payload)
    response["ETag"] = etag
    response["Cache-Control"] = f"public, max-age={max_age}"
    return response
