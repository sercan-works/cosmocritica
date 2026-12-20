"""Tarot on the owner's admin dashboard: the last 30 days of spreads and cards, and the AI
summaries with their estimated cost. Three queries; the dashboard caches the result."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Count
from django.utils import timezone
from django.utils.translation import gettext as _

from cosmocritica.charts.models import Chart

from . import ai, services
from . import labels as L

DAYS = 30
TOP_CARDS = 8


def _spreads(since) -> list[dict]:
    rows = list(
        Chart.objects.filter(module=services.MODULE, created_at__gte=since)
        .values_list("kind")
        .annotate(n=Count("pk"))
        .order_by("-n", "kind")
    )
    total = sum(n for _kind, n in rows) or 1
    items = []
    for kind, n in rows:
        percent = round(100 * n / total)
        items.append(
            {"label": L.label(L.SPREADS, kind), "value": n, "percent": percent, "note": f"{n} · %{percent}"}
        )
    return items


def _top_cards(since) -> list[dict]:
    # The drawn cards live in each reading's JSON (result.cards); count them in the database.
    sql = f"""
        SELECT c->>'card' AS card, COUNT(*) AS n,
               COUNT(*) FILTER (WHERE (c->>'reversed')::boolean) AS reversed
        FROM {Chart._meta.db_table} AS ch
        CROSS JOIN LATERAL jsonb_array_elements(
            CASE WHEN jsonb_typeof(ch.result->'cards') = 'array' THEN ch.result->'cards' ELSE '[]'::jsonb END
        ) AS c
        WHERE ch.module = %s AND ch.created_at >= %s
        GROUP BY 1 ORDER BY n DESC, card LIMIT %s
    """  # the table name is the model's; every value is a parameter
    with connection.cursor() as cursor:
        cursor.execute(sql, [services.MODULE, since, TOP_CARDS])
        rows = cursor.fetchall()
    top = max((n for _card, n, _rev in rows), default=0) or 1
    items = []
    for card, n, reversed_ in rows:
        try:
            name = L.card_name(card)
        except KeyError:  # pragma: no cover - a key the engine no longer knows
            name = card
        note = _("%(n)s kez · %(r)s ters") % {"n": n, "r": reversed_}
        items.append({"label": name, "value": n, "percent": round(100 * n / top), "note": note})
    return items


def _ai(now, since) -> tuple[str, list[dict]]:
    today = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    week = now - timedelta(days=7)
    rows = Chart.objects.filter(
        module=services.MODULE, result__has_key="ai", updated_at__gte=since
    ).values_list("result__ai__created_at", "result__ai__usage")
    windows = {"today": [0, 0.0], "week": [0, 0.0], "month": [0, 0.0]}
    for created, usage in rows:
        try:
            at = datetime.fromisoformat(created)
        except (TypeError, ValueError):
            continue
        spent = ai.cost(usage or {})
        for name, start in (("today", today), ("week", week), ("month", since)):
            if at >= start:
                windows[name][0] += 1
                windows[name][1] += spent

    cap, used = settings.COSMO_TAROT_AI["daily_cap"], ai.used_today()  # a cache read
    month_count = windows["month"][0] or 1
    items = [
        {
            "label": _("Bugün istenen (günlük tavan %(cap)s)") % {"cap": cap},
            "value": used,
            "percent": min(100, round(100 * used / cap)) if cap else 0,
            "note": f"{used} / {cap}",
        }
    ]
    for name, label in (("today", _("Bugün yazılan")), ("week", _("Son 7 gün")), ("month", _("Son 30 gün"))):
        count, spent = windows[name]
        items.append(
            {
                "label": label,
                "value": count,
                "percent": round(100 * count / month_count),
                "note": _("%(n)s özet · ~$%(usd).2f") % {"n": count, "usd": spent},
            }
        )
    title = _("Tarot · yapay zekâ özetleri ve tahmini maliyet")
    conf = settings.COSMO_TAROT_AI
    if not (conf.get("enabled") and settings.ANTHROPIC_API_KEY):  # settings only: no query
        title += " · " + _("kapalı")
    return title, items


def dashboard_panels() -> list[dict]:
    now = timezone.now()
    since = now - timedelta(days=DAYS)
    ai_title, ai_items = _ai(now, since)
    return [
        {"title": _("Tarot · son 30 günün açılımları"), "items": _spreads(since)},
        {"title": _("Tarot · son 30 günün en çok çıkan kartları"), "items": _top_cards(since)},
        {"title": ai_title, "items": ai_items},
    ]
