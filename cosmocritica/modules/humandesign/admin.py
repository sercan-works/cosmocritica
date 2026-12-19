"""Human Design in the owner's admin: stored designs (read-only) and the knowledge base texts.

KB rows are created by the structure sync; editors only write texts, so add and
delete are disabled. Plain ``TranslationAdmin`` (no tabbed variant): the tabbed one
pulls jQuery UI from a CDN, which the CSP and KVKK posture rule out.
"""

from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin, TranslationTabularInline
from unfold.admin import ModelAdmin, TabularInline

from cosmocritica.kb.admin import KBStatusActions

from . import models as m


@admin.register(m.PersonDesign)
class PersonDesignAdmin(ModelAdmin):
    list_display = (
        "person",
        "hd_type",
        "authority",
        "profile",
        "definition",
        "variables",
        "time_certain",
        "computed_at",
    )
    list_filter = (
        "hd_type",
        "authority",
        "profile",
        "definition",
        "projector_kind",
        "time_certain",
        "engine_version",
    )
    search_fields = ("person__name", "cross_key")
    list_select_related = ("person",)
    readonly_fields = [f.name for f in m.PersonDesign._meta.fields]
    date_hierarchy = "computed_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(m.DesignRevision)
class DesignRevisionAdmin(ModelAdmin):
    list_display = ("person", "from_version", "to_version", "reason", "changes", "created_at")
    list_filter = ("reason", "to_version")
    readonly_fields = ("person", "from_version", "to_version", "reason", "changes", "created_at")

    def has_add_permission(self, request):
        return False


class KBAdmin(KBStatusActions, ModelAdmin, TranslationAdmin):
    list_display = ("title", "key", "status", "has_text_flag", "updated_at")
    list_filter = ("status",)
    search_fields = ("title", "key", "keynote")
    readonly_fields = ("key", "slug", "page_link")
    list_per_page = 100

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(boolean=True, description=_("metin var"))
    def has_text_flag(self, obj):
        return obj.has_text

    @admin.display(description=_("sayfa"))
    def page_link(self, obj):
        if obj is None or not obj.pk:
            return "—"
        url = obj.get_absolute_url()
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', url, url)


class GateLineInline(TabularInline, TranslationTabularInline):
    model = m.GateLine
    fields = ("line", "title", "keynote", "status")
    readonly_fields = ("line",)
    extra = 0
    max_num = 6
    can_delete = False
    show_change_link = True


class VariableOptionInline(TabularInline, TranslationTabularInline):
    model = m.VariableOption
    fields = ("number", "key", "title", "keynote", "status")
    readonly_fields = ("number", "key")
    extra = 0
    can_delete = False
    show_change_link = True


@admin.register(m.Gate)
class GateAdmin(KBAdmin):
    list_display = ("number", "title", "center", "quarter", "status", "has_text_flag")
    list_filter = ("status", "center", "quarter")
    list_select_related = ("center", "quarter")
    inlines = [GateLineInline]


@admin.register(m.Variable)
class VariableAdmin(KBAdmin):
    inlines = [VariableOptionInline]


@admin.register(m.Channel)
class ChannelAdmin(KBAdmin):
    list_display = ("key", "title", "channel_type", "circuit", "status", "has_text_flag")
    list_filter = ("status", "channel_type", "circuit")


@admin.register(m.IncarnationCross)
class IncarnationCrossAdmin(KBAdmin):
    list_display = ("title", "key", "angle", "family", "status", "has_text_flag")
    list_filter = ("status", "angle")
    search_fields = ("title", "key", "source_name")


@admin.register(m.GateLine)
class GateLineAdmin(KBStatusActions, ModelAdmin, TranslationAdmin):
    list_display = ("__str__", "gate", "line", "status")
    list_filter = ("status", "line")
    search_fields = ("title", "gate__number")
    readonly_fields = ("gate", "line", "exalted", "detriment")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for model in (
    m.Center,
    m.Quarter,
    m.Circuit,
    m.Planet,
    m.HDType,
    m.Authority,
    m.LineArchetype,
    m.Profile,
    m.DefinitionType,
    m.CrossFamily,
    m.GlossaryTerm,
):
    admin.site.register(model, KBAdmin)
