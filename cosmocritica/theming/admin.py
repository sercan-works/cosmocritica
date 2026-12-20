"""Theme selector in the owner's panel: colour pickers per token, live preview, activate/duplicate."""

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin
from unfold.decorators import action
from unfold.widgets import UnfoldAdminColorInputWidget

from . import tokens as T
from .contrast import contrast_issues
from .models import SiteTheme


def field_name(token_key: str) -> str:
    return "tok_" + token_key.replace("-", "_")


class BaseSiteThemeForm(forms.ModelForm):
    class Meta:
        model = SiteTheme
        fields = (
            "name", "slug", "is_active", "base_preset", "color_scheme", "font_display", "font_body",
            "radius", "background_effect", "glow_strength",
        )  # fmt: skip

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        resolved = self.instance.resolved_tokens()
        for token in T.TOKENS:
            self.fields[field_name(token.key)].initial = resolved[token.key]

    def clean(self):
        cleaned = super().clean()
        for token in T.TOKENS:
            name = field_name(token.key)
            if name in cleaned:
                try:
                    cleaned[name] = T.normalize_color(cleaned[name])
                except T.TokenError as exc:
                    self.add_error(name, str(exc))
        return cleaned

    def save(self, commit=True):
        self.instance.tokens = {t.key: self.cleaned_data[field_name(t.key)] for t in T.TOKENS}
        return super().save(commit)


# Declared (not dynamic) fields, so the admin's fieldsets can reference them.
SiteThemeForm = type(
    "SiteThemeForm",
    (BaseSiteThemeForm,),
    {
        field_name(t.key): forms.CharField(
            label=t.label,
            max_length=7,
            widget=UnfoldAdminColorInputWidget(attrs={"data-token": t.key}),
        )
        for t in T.TOKENS
    },
)


@admin.register(SiteTheme)
class SiteThemeAdmin(ModelAdmin):
    form = SiteThemeForm
    list_display = (
        "name",
        "is_active",
        "is_preset",
        "color_scheme",
        "font_display",
        "font_body",
        "version",
        "updated_at",
    )
    readonly_fields = ("version", "updated_at")
    actions = ["activate_selected", "duplicate_selected"]
    actions_detail = ["activate_detail", "duplicate_detail"]
    change_form_after_template = "theming/admin/preview_panel.html"
    prepopulated_fields = {"slug": ("name",)}

    def get_fieldsets(self, request, obj=None):
        general = (
            None,
            {
                "fields": (
                    ("name", "slug"), "is_active", "base_preset", "color_scheme",
                    ("font_display", "font_body"), ("radius", "glow_strength"), "background_effect", "version",
                )
            },
        )  # fmt: skip
        groups = [
            (
                label,
                {
                    "fields": tuple(field_name(t.key) for t in T.TOKENS if t.group == group),
                    "classes": ["tab"],
                },
            )
            for group, label in T.GROUPS.items()
        ]
        return [general, *groups]

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        extra_context = {
            **(extra_context or {}),
            "font_stacks": {k: f.stack for k, f in T.FONTS.items()},
            "font_tracking": {k: f.tracking for k, f in T.FONTS.items()},
        }
        return super().changeform_view(request, object_id, form_url, extra_context)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and (obj.is_preset or obj.is_active):
            return False
        return super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        for issue in contrast_issues(obj.resolved_tokens()):
            messages.warning(request, _("Düşük kontrast — %(issue)s") % {"issue": issue})

    # -- activation / duplication ---------------------------------------------------

    def _activate(self, request, theme: SiteTheme) -> None:
        theme.is_active = True
        theme.save()
        messages.success(request, _("“%(name)s” artık sitenin teması.") % {"name": theme.name})

    def _duplicate(self, request, theme: SiteTheme) -> SiteTheme:
        base = slugify(f"{theme.slug}-kopya")
        slug, n = base, 2
        while SiteTheme.objects.filter(slug=slug).exists():
            slug, n = f"{base}-{n}", n + 1
        copy = SiteTheme.objects.get(pk=theme.pk)
        copy.pk = None
        copy.name = f"{theme.name} (kopya)"
        copy.slug = slug
        copy.is_active = False
        copy.is_preset = False
        copy.version = 1
        copy.save()
        messages.success(request, _("“%(name)s” oluşturuldu.") % {"name": copy.name})
        return copy

    @admin.action(description=_("Seçili temayı aktif et"))
    def activate_selected(self, request, queryset):
        if queryset.count() != 1:
            messages.error(request, _("Aktif etmek için tek bir tema seçin."))
            return
        self._activate(request, queryset.get())

    @admin.action(description=_("Seçili temaları kopyala"))
    @transaction.atomic
    def duplicate_selected(self, request, queryset):
        for theme in queryset:
            self._duplicate(request, theme)

    @action(description=_("Aktif et"), url_path="aktif-et")
    def activate_detail(self, request, object_id):
        self._activate(request, SiteTheme.objects.get(pk=object_id))
        return redirect(reverse("admin:theming_sitetheme_change", args=[object_id]))

    @action(description=_("Kopyala"), url_path="kopyala")
    def duplicate_detail(self, request, object_id):
        copy = self._duplicate(request, SiteTheme.objects.get(pk=object_id))
        return redirect(reverse("admin:theming_sitetheme_change", args=[copy.pk]))
