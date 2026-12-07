"""Helpers shared by the test suites (not imported by application code)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time

from django.contrib.auth.models import AnonymousUser
from django.http import HttpResponse
from django.test import RequestFactory
from django.utils.html import format_html

from cosmocritica.activity.visitors import COOKIE, _signer, classify

from .registry import ChartKind, ModuleDescriptor

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.5 Safari/605.1.15"
)
BOT_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def signed_visitor_cookie(visitor_id: uuid.UUID) -> str:
    return _signer().sign(str(visitor_id))


def make_request(
    path: str = "/",
    *,
    method: str = "get",
    user=None,
    visitor_id: uuid.UUID | None = None,
    ua: str = BROWSER_UA,
    data: dict | None = None,
    **extra,
):
    """A request that has been through the visitor classification, like in the middleware."""
    request = getattr(RequestFactory(), method)(path, data or {}, HTTP_USER_AGENT=ua, **extra)
    if visitor_id is not None:
        request.COOKIES[COOKIE] = signed_visitor_cookie(visitor_id)
    request.user = user or AnonymousUser()
    classify(request)
    return request


def person_fields(**overrides) -> dict:
    fields = {
        "name": "Ayşe",
        "birth_date": date(1985, 6, 15),
        "birth_time": time(14, 30),
        "place_label": "İzmir, Türkiye",
        "country_code": "TR",
        "latitude": "38.412720",
        "longitude": "27.138380",
        "tz_name": "Europe/Istanbul",
        "birth_utc": datetime(1985, 6, 15, 11, 30, tzinfo=UTC),
        "utc_offset_minutes": 180.0,
        "tzdb_version": "2025b",
        "fingerprint": uuid.uuid4().hex,
    }
    return fields | overrides


def fake_detail_view(request, chart):
    return HttpResponse(format_html("<h1>{}</h1>", chart.title))


FAKE_MODULE = ModuleDescriptor(
    slug="testmod",
    name="Test modülü",
    description="Yalnızca testler için.",
    index_url_name="core:home",
    order=5,
    chart_detail_view="cosmocritica.core.testing.fake_detail_view",
    chart_kinds=(
        ChartKind("single", "Tek kişi", "Kişisel harita", "core:home"),
        ChartKind("group", "Grup", "3–5 kişi", "core:home", min_people=3, max_people=5),
    ),
)
