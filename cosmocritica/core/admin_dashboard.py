"""The owner's admin dashboard (Unfold ``DASHBOARD_CALLBACK``).

Everything is computed in a bounded number of queries and cached for five minutes:
the numbers are for a glance, not for accounting. Modules add their own
distributions through the registry ``admin_dashboard`` hook.
"""

from __future__ import annotations

import json
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.translation import gettext as _

from .registry import registry

CACHE_KEY = "admin-dashboard:v1"
CACHE_SECONDS = 5 * 60
DAYS = 14
FEED_SIZE = 15
PEOPLE_SIZE = 8


def theme_css_url(request) -> str:
    from cosmocritica.theming.services import active_theme

    return active_theme().css_url


def admin_css_url(request) -> str:
    from django.templatetags.static import static

    return static("dist/admin.css")


def dashboard_callback(request, context):
    data = cache.get(CACHE_KEY)
    if data is None:
        data = build_dashboard()
        cache.set(CACHE_KEY, data, CACHE_SECONDS)
    context["dashboard"] = data
    return context


def _change_url(obj) -> str:
    meta = obj._meta
    return reverse(f"admin:{meta.app_label}_{meta.model_name}_change", args=[obj.pk])


def _changelist(model, query: str = "") -> str:
    meta = model._meta
    url = reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist")
    return f"{url}?{query}" if query else url


def _percent_rows(rows: list[tuple[str, int]]) -> list[dict]:
    top = max((n for _label, n in rows), default=0) or 1
    return [{"label": label, "value": n, "percent": round(100 * n / top)} for label, n in rows]


def build_dashboard(now=None) -> dict:
    from cosmocritica.accounts.models import User
    from cosmocritica.activity.models import ActivityLog, EventType, Visitor
    from cosmocritica.charts.models import Chart, Person

    now = now or timezone.now()
    today = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    week = now - timedelta(days=7)
    month = now - timedelta(days=30)
    since = today - timedelta(days=DAYS - 1)

    charts = Chart.objects.aggregate(
        today=Count("pk", filter=Q(created_at__gte=today)),
        week=Count("pk", filter=Q(created_at__gte=week)),
        total=Count("pk", filter=Q(deleted_at__isnull=True)),
    )
    people = Person.objects.aggregate(
        today=Count("pk", filter=Q(created_at__gte=today)),
        week=Count("pk", filter=Q(created_at__gte=week)),
        total=Count("pk", filter=Q(deleted_at__isnull=True)),
    )
    users = User.objects.aggregate(week=Count("pk", filter=Q(date_joined__gte=week)), total=Count("pk"))
    visitors = Visitor.objects.aggregate(
        day=Count("pk", filter=Q(last_seen_at__gte=now - timedelta(days=1))),
        week=Count("pk", filter=Q(created_at__gte=week)),
    )
    kpis = [
        {
            "label": _("Bugün oluşturulan harita"),
            "value": charts["today"],
            "note": _("son 7 gün: %(n)s · toplam: %(t)s") % {"n": charts["week"], "t": charts["total"]},
            "href": _changelist(Chart),
        },
        {
            "label": _("Bugün eklenen kişi"),
            "value": people["today"],
            "note": _("son 7 gün: %(n)s · toplam: %(t)s") % {"n": people["week"], "t": people["total"]},
            "href": _changelist(Person),
        },
        {
            "label": _("Son 24 saatte ziyaretçi"),
            "value": visitors["day"],
            "note": _("son 7 günde yeni: %(n)s") % {"n": visitors["week"]},
            "href": _changelist(Visitor),
        },
        {
            "label": _("Üye"),
            "value": users["total"],
            "note": _("son 7 günde katılan: %(n)s") % {"n": users["week"]},
            "href": _changelist(User),
        },
    ]

    # Charts per day for the last two weeks (local days).
    per_day = dict(
        Chart.objects.filter(created_at__gte=since)
        .annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .values("day")
        .annotate(n=Count("pk"))
        .values_list("day", "n")
    )
    days = [(since + timedelta(days=i)).date() for i in range(DAYS)]
    daily_chart = json.dumps(
        {
            "labels": [date_format(d, "j M") for d in days],
            "datasets": [
                {
                    "label": _("Harita"),
                    "data": [per_day.get(d, 0) for d in days],
                    "backgroundColor": "var(--color-primary-600)",
                }
            ],
        }
    )

    kinds = []
    for row in (
        Chart.objects.filter(created_at__gte=week)
        .values("module", "kind")
        .annotate(n=Count("pk"))
        .order_by("-n")
    ):
        kind = registry.kind(row["module"], row["kind"])
        kinds.append((str(kind.title) if kind else f"{row['module']}.{row['kind']}", row["n"]))

    recent = list(Person.objects.select_related("owner").order_by("-created_at", "-pk")[:PEOPLE_SIZE])
    summaries: dict[int, list[str]] = {}
    for module in registry.enabled():
        if module.person_summarizer:
            for pk, text in module.person_summarizer(recent).items():
                summaries.setdefault(pk, []).append(text)
    people_rows = [
        [
            format_html('<a class="text-primary-600" href="{}">{}</a>', _change_url(p), p.name),
            _birth_text(p),
            p.place_label or "—",
            " · ".join(summaries.get(p.pk, [])) or "—",
            p.owner.email if p.owner_id else _("anonim"),
            date_format(timezone.localtime(p.created_at), "j M H:i"),
        ]
        for p in recent
    ]

    feed = list(
        ActivityLog.objects.exclude(event=EventType.PAGE_VIEW)
        .select_related("user", "person", "chart")
        .order_by("-pk")[:FEED_SIZE]
    )
    feed_rows = [
        [
            date_format(timezone.localtime(log.created_at), "j M H:i"),
            log.get_event_display(),
            _actor(log),
            _subject(log),
        ]
        for log in feed
    ]

    cities = _percent_rows(
        list(
            Person.objects.filter(created_at__gte=month)
            .exclude(place_label="")
            .values("place_label")
            .annotate(n=Count("pk"))
            .order_by("-n", "place_label")
            .values_list("place_label", "n")[:8]
        )
    )
    searches = _percent_rows(
        [
            (q, n)
            for q, n in ActivityLog.objects.filter(event=EventType.KB_SEARCH, created_at__gte=week)
            .values("metadata__q")
            .annotate(n=Count("pk"))
            .order_by("-n")
            .values_list("metadata__q", "n")[:8]
            if q
        ]
    )

    panels = []
    for module in registry.enabled():
        if module.dashboard_panels:
            panels += module.dashboard_panels()

    return {
        "generated_at": date_format(timezone.localtime(now), "j M Y H:i"),
        "kpis": kpis,
        "daily_chart": daily_chart,
        "kinds": _percent_rows(kinds),
        "people": {
            "headers": [_("Kişi"), _("Doğum"), _("Yer"), _("Özet"), _("Sahip"), _("Eklendi")],
            "rows": people_rows,
        },
        "people_url": _changelist(Person),
        "feed": {"headers": [_("Zaman"), _("Olay"), _("Kim"), _("Ne")], "rows": feed_rows},
        "feed_url": _changelist(ActivityLog),
        "cities": cities,
        "searches": searches,
        "panels": panels,
    }


def _birth_text(person) -> str:
    text = date_format(person.birth_date, "j M Y")
    if person.birth_time:
        text += " " + person.birth_time.strftime("%H:%M")
    elif person.time_accuracy == "unknown":
        text += " · " + _("saat bilinmiyor")
    return text


def _actor(log) -> str:
    if log.user_id:
        return log.user.email
    if log.visitor_id:
        return format_html(
            '<a class="text-primary-600" href="{}">{}</a>',
            reverse("admin:activity_visitor_change", args=[log.visitor_id]),
            str(log.visitor_id)[:8],
        )
    return "—"


def _subject(log) -> str:
    if log.chart_id:
        return format_html(
            '<a class="text-primary-600" href="{}">{}</a>', _change_url(log.chart), log.chart.title
        )
    if log.person_id:
        return format_html(
            '<a class="text-primary-600" href="{}">{}</a>', _change_url(log.person), log.person.name
        )
    if log.event == "kb_search":
        return f"“{log.metadata.get('q', '')}”"
    return log.object_key or log.path or "—"
