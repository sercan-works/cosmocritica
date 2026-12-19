"""Astrology in the owner's admin: stored natal charts (read-only) and the reading texts.

Reading-text rows are created by the structure sync; editors only write texts, so add
and delete are disabled. Plain ``TranslationAdmin``, as in the Human Design KB (the
tabbed variant pulls jQuery UI from a CDN).
"""

from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin
from unfold.admin import ModelAdmin

from cosmocritica.kb.admin import KBStatusActions

from .models import AstroText, PersonNatal


@admin.register(PersonNatal)
class PersonNatalAdmin(ModelAdmin):
    list_display = (
        "person",
        "sun_sign",
        "moon_sign",
        "asc_sign",
        "house_system_used",
        "time_certain",
        "computed_at",
    )
    list_filter = ("sun_sign", "moon_sign", "asc_sign", "time_known", "time_certain", "engine_version")
    search_fields = ("person__name",)
    list_select_related = ("person",)
    readonly_fields = [f.name for f in PersonNatal._meta.fields]
    date_hierarchy = "computed_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AstroText)
class AstroTextAdmin(KBStatusActions, ModelAdmin, TranslationAdmin):
    list_display = ("title", "keynote", "status", "has_text_flag", "updated_at")
    list_filter = ("status", "kind", "body", "sign", "house")
    search_fields = ("title", "key", "keynote", "summary")
    readonly_fields = ("key", "kind", "body", "sign", "house")
    fields = ("key", "title", "keynote", "summary", "body_md", "status")
    list_per_page = 100

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(boolean=True, description=_("metin var"))
    def has_text_flag(self, obj):
        return obj.has_text
