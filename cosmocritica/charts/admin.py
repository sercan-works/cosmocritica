from django.contrib import admin
from django.db.models import Q
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin, TabularInline

from cosmocritica.activity.admin import timeline
from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.core.registry import registry

from .models import Chart, ChartMember, Person


class MembershipInline(TabularInline):
    model = ChartMember
    fk_name = "person"
    extra = 0
    fields = ("chart", "role", "label", "order")
    readonly_fields = fields
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Person)
class PersonAdmin(ModelAdmin):
    list_display = (
        "name", "birth_date", "birth_time", "time_accuracy", "place_label", "owner", "visitor_short",
        "created_at", "is_deleted",
    )  # fmt: skip
    list_filter = ("time_accuracy", "local_time_status", "country_code", "is_self")
    search_fields = ("name", "place_label", "owner__email", "created_ip")
    date_hierarchy = "created_at"
    show_full_result_count = False
    list_select_related = ("owner",)
    raw_id_fields = ("owner", "visitor", "city")
    inlines = [MembershipInline]
    readonly_fields = (
        "public_id", "birth_utc", "utc_offset_minutes", "local_time_status", "tzdb_version", "fingerprint",
        "created_ip", "created_user_agent", "created_at", "updated_at", "activity_link", "module_preview",
        "recent_activity",
    )  # fmt: skip
    fieldsets = (
        (None, {"fields": ("public_id", "name", "is_self", "gender", "owner", "visitor", "activity_link")}),
        (_("Haritası"), {"fields": ("module_preview",)}),
        (_("Son hareketler"), {"fields": ("recent_activity",)}),
        (_("Doğum"), {"fields": ("birth_date", "birth_time", "time_accuracy", "time_window_minutes")}),
        (_("Yer"), {"fields": ("city", "place_label", "country_code", "latitude", "longitude", "tz_name", "tz_override_minutes", "fold")}),
        (_("Çözümlenen an"), {"fields": ("birth_utc", "utc_offset_minutes", "local_time_status", "tzdb_version")}),
        (_("Kayıt"), {"fields": ("fingerprint", "created_ip", "created_user_agent", "created_at", "updated_at", "deleted_at")}),
    )  # fmt: skip

    @admin.display(description=_("ziyaretçi"))
    def visitor_short(self, obj):
        return str(obj.visitor_id)[:8] if obj.visitor_id else "—"

    @admin.display(description=_("silindi"), boolean=True)
    def is_deleted(self, obj):
        return obj.deleted_at is not None

    @admin.display(description=_("aktivite"))
    def activity_link(self, obj):
        if not obj.pk:
            return "—"
        url = reverse("admin:activity_activitylog_changelist") + f"?person__id__exact={obj.pk}"
        return format_html('<a href="{}">{}</a>', url, _("Aktiviteyi gör"))

    @admin.display(description=_("modüller"))
    def module_preview(self, obj):
        if not obj.pk:
            return "—"
        parts = [m.person_previewer(obj) for m in registry.enabled() if m.person_previewer]
        parts = [p for p in parts if p]
        return format_html_join("", "{}", ((p,) for p in parts)) if parts else "—"

    @admin.display(description=_("son hareketler"))
    def recent_activity(self, obj):
        """What this person's creator did around them (page views left out)."""
        if not obj.pk:
            return "—"
        who = Q(person=obj) | Q(chart__members__person=obj)
        if obj.visitor_id:
            who |= Q(visitor_id=obj.visitor_id)
        if obj.owner_id:
            who |= Q(user_id=obj.owner_id)
        logs = ActivityLog.objects.filter(pk__in=ActivityLog.objects.filter(who).values("pk"))
        url = reverse("admin:activity_activitylog_changelist") + f"?person__id__exact={obj.pk}"
        return timeline(logs.exclude(event=EventType.PAGE_VIEW), more_url=url)


class MemberInline(TabularInline):
    model = ChartMember
    extra = 0
    fields = ("person", "role", "label", "order")
    raw_id_fields = ("person",)


@admin.register(Chart)
class ChartAdmin(ModelAdmin):
    list_display = ("title", "module", "kind", "owner", "visibility", "status", "view_count", "created_at")
    list_filter = ("module", "kind", "visibility", "status")
    search_fields = ("title", "owner__email", "people__name")
    date_hierarchy = "created_at"
    show_full_result_count = False
    list_select_related = ("owner",)
    raw_id_fields = ("owner", "visitor")
    inlines = [MemberInline]
    readonly_fields = (
        "public_id", "engine_version", "input_hash", "result", "created_ip", "created_at", "updated_at",
        "computed_at", "last_viewed_at", "view_count", "site_link",
    )  # fmt: skip

    @admin.display(description=_("sitede aç"))
    def site_link(self, obj):
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">{}</a>', obj.get_absolute_url(), _("Aç")
        )
