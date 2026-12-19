"""Tarot knowledge base in the owner's admin. Rows come from the engine: no adding or deleting."""

from __future__ import annotations

from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin
from unfold.admin import ModelAdmin

from cosmocritica.kb.admin import KBStatusActions

from .models import TarotCard, TarotText


class _EngineRows(KBStatusActions, ModelAdmin, TranslationAdmin):
    list_per_page = 100

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(boolean=True, description=_("metin var"))
    def has_text_flag(self, obj):
        return obj.has_text


@admin.register(TarotCard)
class TarotCardAdmin(_EngineRows):
    list_display = ("title", "keynote", "arcana", "suit", "status", "has_text_flag", "updated_at")
    list_filter = ("status", "arcana", "suit", "element")
    search_fields = ("title", "key", "slug", "keynote", "summary")
    readonly_fields = ("key", "slug", "arcana", "suit", "number", "element", "astro")
    fields = (
        "key",
        "slug",
        "title",
        "keynote",
        "summary",
        "body_md",
        "upright_keywords",
        "reversed_keywords",
        "seo_description",
        "status",
        "arcana",
        "suit",
        "number",
        "element",
        "astro",
    )


@admin.register(TarotText)
class TarotTextAdmin(_EngineRows):
    list_display = ("title", "keynote", "status", "has_text_flag", "updated_at")
    list_filter = ("status", "kind", "topic", "orientation", "spread")
    search_fields = ("title", "key", "keynote", "summary")
    readonly_fields = ("key", "kind", "card", "topic", "orientation", "spread", "position")
    fields = ("key", "title", "keynote", "summary", "body_md", "status")
