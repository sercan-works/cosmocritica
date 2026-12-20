"""Assistant conversations in the owner's admin: who talked, how much it cost, read-only transcript.

Who may use the assistant is set on the account or group: the permission
"assistant | sohbet | AI asistanı kullanabilir" (superusers always can).
"""

from __future__ import annotations

from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin

from . import presenters
from .models import Conversation


@admin.register(Conversation)
class ConversationAdmin(ModelAdmin):
    list_display = ("__str__", "owner", "model", "depth", "message_count", "cost_usd", "updated_at")
    list_filter = ("depth", "model", "updated_at")
    search_fields = ("title", "owner__email")
    readonly_fields = (
        "public_id",
        "owner",
        "title",
        "model",
        "depth",
        "input_tokens",
        "output_tokens",
        "cache_write_tokens",
        "cache_read_tokens",
        "cost_usd",
        "created_at",
        "updated_at",
        "transcript",
    )
    fieldsets = (
        (None, {"fields": ("title", "owner", "model", "depth", "created_at", "updated_at", "public_id")}),
        (
            _("Kullanım"),
            {
                "fields": (
                    "cost_usd",
                    "input_tokens",
                    "output_tokens",
                    "cache_write_tokens",
                    "cache_read_tokens",
                )
            },
        ),
        (_("Sohbet"), {"fields": ("transcript",)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("owner").annotate(n_messages=Count("messages"))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description=_("mesaj"), ordering="n_messages")
    def message_count(self, obj):
        return obj.n_messages

    @admin.display(description=_("sohbet"))
    def transcript(self, obj):
        pieces = []
        for turn in presenters.turns(obj):
            pieces.append(format_html('<p style="font-weight:600;margin-top:1.25rem">{}</p>', turn.prompt))
            for part in turn.parts:
                if part.kind == "tool":
                    pieces.append(format_html('<p style="opacity:.65;font-size:.85em">[{}]</p>', part.label))
                else:
                    pieces.append(format_html("<div>{}</div>", part.html))  # sanitised Markdown
        return mark_safe("".join(pieces))  # every piece went through format_html
