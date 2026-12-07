"""Client IP extraction that can't be spoofed through X-Forwarded-For."""

from django.conf import settings


def get_client_ip(request) -> str:
    """Return the real client IP.

    With ``TRUSTED_PROXY_COUNT = n`` reverse proxies in front of Django, each one
    appends the address it received the request from to ``X-Forwarded-For``. The
    client is therefore the *n*-th address from the right; anything further left
    is client-supplied and untrustworthy. With 0 proxies, ``REMOTE_ADDR`` is used.
    """
    remote = request.META.get("REMOTE_ADDR", "") or "0.0.0.0"
    proxies = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    if proxies <= 0:
        return remote
    forwarded = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
    if len(forwarded) < proxies:
        return remote
    return forwarded[-proxies]
