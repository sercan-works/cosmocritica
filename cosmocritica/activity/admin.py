import json

from django.contrib import admin
from django.core.paginator import Paginator
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.functional import cached_property
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin

from .models import ActivityLog, EventType, Visitor

TIMELINE_SIZE = 40


def _event_detail(log: ActivityLog) -> str:
    if log.chart_id:
        return log.chart.title
    if log.person_id:
        return log.person.name
    if log.event == EventType.KB_SEARCH:
        return f"“{log.metadata.get('q', '')}”"
    return log.object_key or log.path


def timeline(queryset, *, limit: int = TIMELINE_SIZE, more_url: str = ""):
    """The latest events of a queryset as a compact list, newest first (for change pages)."""
    logs = list(queryset.select_related("chart", "person").order_by("-pk")[:limit])
    if not logs:
        return "—"
    items = format_html_join(
        "",
        "<li><time>{}</time> <strong>{}</strong> {}</li>",
        (
            (
                date_format(timezone.localtime(log.created_at), "j M Y H:i"),
                log.get_event_display(),
                _event_detail(log),
            )
            for log in logs
        ),
    )
    more = format_html('<li><a href="{}">{}</a></li>', more_url, _("Tümünü gör")) if more_url else ""
    return format_html('<ol class="cc-admin-timeline">{}{}</ol>', items, more)


class EstimatedCountPaginator(Paginator):
    """Unfiltered lists of a large table use the planner's row estimate instead of COUNT(*)."""

    EXACT_BELOW = 50_000

    @cached_property
    def count(self) -> int:
        query = self.object_list.query
        if not query.where and connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT reltuples::bigint FROM pg_class WHERE oid = %s::regclass",
                    [self.object_list.model._meta.db_table],
                )
                row = cursor.fetchone()
            if row and row[0] >= self.EXACT_BELOW:
                return int(row[0])
        return super().count


@admin.register(Visitor)
class VisitorAdmin(ModelAdmin):
    list_display = (
        "short_id", "user", "last_seen_at", "device", "browser", "os", "page_views", "charts_created",
        "is_blocked", "activity_link",
    )  # fmt: skip
    list_filter = ("is_blocked", "device", "browser", "os")
    search_fields = ("id", "first_ip", "last_ip", "user__email", "utm_source", "utm_campaign", "referrer")
    list_editable = ("is_blocked",)
    date_hierarchy = "created_at"
    show_full_result_count = False
    readonly_fields = (
        "id", "created_at", "last_seen_at", "first_ip", "last_ip", "user_agent", "device", "browser", "os",
        "referrer", "landing_path", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
        "user", "page_views", "charts_created", "activity_link", "people_link", "recent_activity",
    )  # fmt: skip
    fieldsets = (
        (None, {"fields": ("id", "user", "is_blocked", "owner_notes", "activity_link", "people_link")}),
        (_("Son hareketler"), {"fields": ("recent_activity",)}),
        (_("Görülme"), {"fields": ("created_at", "last_seen_at", "first_ip", "last_ip", "page_views", "charts_created")}),
        (_("Cihaz"), {"fields": ("user_agent", "device", "browser", "os")}),
        (_("Kaynak"), {"fields": ("referrer", "landing_path", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")}),
    )  # fmt: skip

    def has_add_permission(self, request):
        return False

    @admin.display(description=_("ziyaretçi"), ordering="id")
    def short_id(self, obj):
        return str(obj.id)[:8]

    @admin.display(description=_("aktivite"))
    def activity_link(self, obj):
        url = reverse("admin:activity_activitylog_changelist") + f"?visitor__id__exact={obj.pk}"
        return format_html('<a href="{}">{}</a>', url, _("Aktiviteyi gör"))

    @admin.display(description=_("girdiği kişiler"))
    def people_link(self, obj):
        from cosmocritica.charts.models import Person

        count = Person.objects.filter(visitor=obj).count()
        url = reverse("admin:charts_person_changelist") + f"?visitor__id__exact={obj.pk}"
        return format_html('<a href="{}">{}</a>', url, count)

    @admin.display(description=_("son hareketler"))
    def recent_activity(self, obj):
        url = reverse("admin:activity_activitylog_changelist") + f"?visitor__id__exact={obj.pk}"
        return timeline(ActivityLog.objects.filter(visitor_id=obj.pk), more_url=url)


@admin.register(ActivityLog)
class ActivityLogAdmin(ModelAdmin):
    list_display = (
        "created_at",
        "event",
        "visitor_short",
        "user",
        "person",
        "chart",
        "object_key",
        "path",
        "ip",
    )
    list_filter = ("event",)
    search_fields = ("ip", "path", "object_key", "user__email", "person__name")
    date_hierarchy = "created_at"
    show_full_result_count = False
    list_select_related = ("user", "person", "chart")
    list_per_page = 100
    paginator = EstimatedCountPaginator

    def get_readonly_fields(self, request, obj=None):
        return [*(f.name for f in self.model._meta.fields if f.name != "metadata"), "metadata_pretty"]

    def get_exclude(self, request, obj=None):
        return ("metadata",)

    @admin.display(description=_("ayrıntılar"))
    def metadata_pretty(self, obj):
        if not obj.metadata:
            return "—"
        return format_html("<pre>{}</pre>", json.dumps(obj.metadata, ensure_ascii=False, indent=2))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    @admin.display(description=_("ziyaretçi"))
    def visitor_short(self, obj):
        if not obj.visitor_id:
            return "—"
        url = reverse("admin:activity_activitylog_changelist") + f"?visitor__id__exact={obj.visitor_id}"
        return format_html('<a href="{}">{}</a>', url, str(obj.visitor_id)[:8])
