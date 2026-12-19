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

from . import kb_keys as K
from .models import NODE_LIST_FIELDS, AstroText, PersonNatal

NAMES_HELP = _(
    "İsimler yer tutucuyla yazılır: açı metinlerinde {a} çiftteki ilk noktanın sahibi, {b} ikincinin; "
    "ev metinlerinde {a} gezegenin sahibi, {b} evin sahibi. Ekler ünlü "
    "uyumuna göre eklenir: {a:nin} → Ayşe’nin / Mehmet’in, {a:i} → Ayşe’yi, {a:e} → Ayşe’ye, "
    "{a:de} → Ayşe’de, {a:den} → Ayşe’den, {a:le} → Ayşe’yle."
)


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
    list_filter = ("status", "kind", "body", "other", "tone", "sign", "house")
    search_fields = ("title", "key", "keynote", "summary")
    readonly_fields = ("key", "kind", "body", "other", "tone", "sign", "house")
    fields = ("key", "title", "keynote", "summary", "body_md", "status")
    list_per_page = 100

    def get_fields(self, request, obj=None):
        fields = super().get_fields(request, obj)
        if obj is not None and K.has_lists(obj.key):
            # Node axes and the money texts also list what to lean into and what to loosen.
            return (*fields[:-1], *NODE_LIST_FIELDS, fields[-1])
        return fields

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        if obj is not None and K.has_names(obj.key):
            # Synastry pair texts name the two people through placeholders.
            for name, field in form.base_fields.items():
                if name.startswith(("keynote", "summary")):
                    field.help_text = NAMES_HELP
        return form

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(boolean=True, description=_("metin var"))
    def has_text_flag(self, obj):
        return obj.has_text
