from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from . import tokens as T


class SiteTheme(models.Model):
    name = models.CharField(_("ad"), max_length=80)
    slug = models.SlugField(_("kısa ad"), max_length=80, unique=True)
    is_active = models.BooleanField(_("aktif"), default=False)
    is_preset = models.BooleanField(_("hazır tema"), default=False, editable=False)
    base_preset = models.CharField(
        _("temel alınan hazır tema"),
        max_length=40,
        choices=[(k, v["name"]) for k, v in T.PRESETS.items()],
        default=T.DEFAULT_PRESET,
        help_text=_("Düzenlenmemiş renkler bu temadan alınır."),
    )
    color_scheme = models.CharField(
        _("renk şeması"), max_length=8, choices=list(T.COLOR_SCHEMES.items()), default="dark"
    )
    tokens = models.JSONField(_("renkler"), default=dict, blank=True)
    font_display = models.CharField(
        _("başlık fontu"),
        max_length=40,
        choices=[(f.key, f.label) for f in T.FONTS.values()],
        default="cinzel",
    )
    font_body = models.CharField(
        _("metin fontu"), max_length=40, choices=[(f.key, f.label) for f in T.FONTS.values()], default="inter"
    )
    radius = models.PositiveSmallIntegerField(
        _("köşe yuvarlaklığı (px)"), default=14, validators=[MaxValueValidator(40)]
    )
    background_effect = models.CharField(
        _("arka plan efekti"), max_length=10, choices=list(T.BACKGROUND_EFFECTS.items()), default="stars"
    )
    glow_strength = models.FloatField(
        _("parıltı gücü"), default=0.7, validators=[MinValueValidator(0.0), MaxValueValidator(1.0)]
    )
    version = models.PositiveIntegerField(_("sürüm"), default=1, editable=False)
    updated_at = models.DateTimeField(_("güncellendi"), auto_now=True)

    class Meta:
        verbose_name = _("site teması")
        verbose_name_plural = _("site temaları")
        ordering = ["-is_active", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"], condition=Q(is_active=True), name="single_active_theme"
            )
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        self.tokens = T.validate_tokens(self.tokens or {})
        if self.pk is not None:
            self.version = (
                type(self).objects.filter(pk=self.pk).values_list("version", flat=True).first() or 0
            ) + 1
        with transaction.atomic():
            if self.is_active:
                type(self).objects.filter(is_active=True).exclude(pk=self.pk).update(is_active=False)
            super().save(*args, **kwargs)

    def validate_constraints(self, exclude=None):
        # save() switches the previously active theme off, so "only one active theme" must not
        # reject a form that activates this one.
        super().validate_constraints(exclude={*(exclude or ()), "is_active"})

    def clean(self):
        try:
            self.tokens = T.validate_tokens(self.tokens or {})
        except T.TokenError as exc:
            raise ValidationError({"tokens": str(exc)}) from exc

    def resolved_tokens(self) -> dict[str, str]:
        return T.resolve_tokens(self.tokens, self.base_preset)

    def css(self) -> str:
        return T.render_css(
            tokens=self.resolved_tokens(),
            color_scheme=self.color_scheme,
            font_display=self.font_display,
            font_body=self.font_body,
            radius=self.radius,
            glow_strength=self.glow_strength,
        )

    def css_url(self) -> str:
        return reverse("theming:css", kwargs={"slug": self.slug, "version": self.version})

    @classmethod
    def from_preset(cls, slug: str, **overrides) -> "SiteTheme":
        p = T.PRESETS[slug]
        return cls(
            name=p["name"],
            slug=slug,
            base_preset=slug,
            color_scheme=p["color_scheme"],
            tokens=dict(p["tokens"]),
            font_display=p["font_display"],
            font_body=p["font_body"],
            radius=p["radius"],
            background_effect=p["background_effect"],
            glow_strength=p["glow_strength"],
            **overrides,
        )
