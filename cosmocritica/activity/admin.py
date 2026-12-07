from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin

from .models import ActivityLog, Visitor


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
        "user", "page_views", "charts_created", "activity_link",
    )  # fmt: skip
    fieldsets = (
        (None, {"fields": ("id", "user", "is_blocked", "owner_notes", "activity_link")}),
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

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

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
