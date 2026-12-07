"""Visitor identity + page-view logging (≤ 2 writes per page view)."""

import time

from django.conf import settings

from .events import log_event
from .models import EventType
from .visitors import classify, get_visitor, record_page_view, set_cookies

SKIP_PREFIXES = (
    "/static/",
    "/media/",
    "/api/",
    "/saglik/",
    "/tema/",
    "/favicon",
    "/robots.txt",
    "/sitemap",
    "/__",
)


class VisitorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.admin_prefix = "/" + settings.ADMIN_URL_PREFIX.lstrip("/")

    def __call__(self, request):
        classify(request)
        started = time.monotonic()
        response = self.get_response(request)
        if self._is_page_view(request, response):
            # Views that log a richer event themselves (chart_viewed, kb_viewed…) set
            # request.activity_logged so the same hit isn't logged twice.
            if not getattr(request, "activity_logged", False):
                log_event(
                    request,
                    EventType.PAGE_VIEW,
                    status_code=response.status_code,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    meaningful=False,
                )
            visitor = get_visitor(request)
            if visitor:
                record_page_view(request, visitor)
        set_cookies(request, response)
        return response

    def _is_page_view(self, request, response) -> bool:
        if request.is_bot or request.method != "GET" or getattr(request, "htmx", False):
            return False
        if request.path.startswith(SKIP_PREFIXES) or request.path.startswith(self.admin_prefix):
            return False
        if response.status_code != 200:
            return False
        return response.get("Content-Type", "").startswith("text/html")
