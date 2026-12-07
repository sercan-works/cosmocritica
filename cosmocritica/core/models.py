from django.db import models
from django.utils.translation import gettext_lazy as _


class ModuleSetting(models.Model):
    """Owner-controlled switches for a registered module (see core.registry)."""

    slug = models.SlugField(_("modül"), max_length=40, unique=True)
    enabled = models.BooleanField(_("açık"), default=True)
    show_in_nav = models.BooleanField(_("menüde göster"), default=True)
    nav_order = models.PositiveSmallIntegerField(_("menü sırası"), default=100)
    owns_hero = models.BooleanField(
        _("ana sayfa hero'su"), default=False, help_text=_("Ana sayfadaki hero bu modülden gelir.")
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("modül ayarı")
        verbose_name_plural = _("modül ayarları")
        ordering = ["nav_order", "slug"]
        constraints = [
            models.UniqueConstraint(
                fields=["owns_hero"], condition=models.Q(owns_hero=True), name="single_hero_module"
            )
        ]

    def __str__(self) -> str:
        from .registry import registry

        descriptor = registry.get(self.slug)
        return str(descriptor.name) if descriptor else self.slug
