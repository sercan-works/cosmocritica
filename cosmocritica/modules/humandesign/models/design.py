"""Human Design results stored per person (the person's birth data lives in ``charts.Person``)."""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from ..labels import AUTHORITIES, DEFINITIONS, PROJECTOR_KINDS, TYPES

#: Attributes whose change between engine versions is worth a revision record.
TRACKED_ATTRIBUTES = ("type", "authority", "profile", "definition", "cross_key", "variables")


def _choices(vocabulary: dict) -> list[tuple[str, str]]:
    return [(key, term.label) for key, term in vocabulary.items()]


class PersonDesign(models.Model):
    """Cached engine output for one person. The person's input is the truth; this is recomputable.

    Stale when ``input_hash`` (birth instant, ephemeris, node mode, engine MINOR)
    differs from what the current engine would compute, see ``services.ensure_design``.
    """

    person = models.OneToOneField(
        "charts.Person", on_delete=models.CASCADE, primary_key=True, related_name="hd_design"
    )
    engine_version = models.CharField(_("motor sürümü"), max_length=16)
    input_hash = models.CharField(max_length=64)
    provider = models.CharField(_("efemeris"), max_length=40)
    node_mode = models.CharField(_("düğüm"), max_length=8)
    birth_utc = models.DateTimeField(_("doğum anı (UTC)"))
    design_utc = models.DateTimeField(_("tasarım anı (UTC)"))
    #: ``{"personality": {body: activation}, "design": {...}}``
    activations = models.JSONField(default=dict)
    #: Everything the engine derived (type, authority, centres, channels, gates, cross, variables…).
    analysis = models.JSONField(default=dict)
    #: For approximate/unknown birth times: which attributes vary across the possible window.
    uncertainty = models.JSONField(null=True, blank=True)

    # Denormalised for filtering and statistics in the admin.
    hd_type = models.CharField(_("tip"), max_length=24, choices=_choices(TYPES), db_index=True)
    projector_kind = models.CharField(
        _("projektör türü"), max_length=10, choices=_choices(PROJECTOR_KINDS), blank=True
    )
    authority = models.CharField(_("otorite"), max_length=16, choices=_choices(AUTHORITIES), db_index=True)
    profile = models.CharField(_("profil"), max_length=3, db_index=True)
    definition = models.CharField(_("tanım"), max_length=16, choices=_choices(DEFINITIONS))
    cross_key = models.CharField(_("enkarnasyon haçı"), max_length=8, db_index=True)
    cross_angle = models.CharField(_("haç açısı"), max_length=1)
    p_sun_gate = models.PositiveSmallIntegerField(_("kişilik Güneş kapısı"))
    variables = models.CharField(_("değişkenler"), max_length=8, blank=True)
    time_certain = models.BooleanField(
        _("saat kesin"),
        default=True,
        help_text=_("Hayır ise doğum saati belirsiz ve en az bir temel özellik pencere içinde değişiyor."),
    )
    computed_at = models.DateTimeField(_("hesaplandı"), auto_now=True)

    class Meta:
        verbose_name = _("Human Design tasarımı")
        verbose_name_plural = _("Human Design tasarımları")

    def __str__(self) -> str:
        return f"{self.person} · {self.get_hd_type_display()} {self.profile}"

    def as_result(self) -> dict:
        """The stored output in the shape ``engine.compute_personal`` returns."""
        return {**self.analysis, **self.activations}

    def tracked(self) -> dict[str, str]:
        return {
            "type": self.hd_type,
            "authority": self.authority,
            "profile": self.profile,
            "definition": self.definition,
            "cross_key": self.cross_key,
            "variables": self.variables,
        }


class DesignRevision(models.Model):
    """A recomputation changed a headline attribute (engine upgrade, corrected birth data)."""

    person = models.ForeignKey("charts.Person", on_delete=models.CASCADE, related_name="hd_revisions")
    from_version = models.CharField(_("önceki motor sürümü"), max_length=16)
    to_version = models.CharField(_("yeni motor sürümü"), max_length=16)
    reason = models.CharField(_("neden"), max_length=20)
    #: ``{"type": ["generator", "manifesting_generator"], …}``
    changes = models.JSONField(default=dict)
    created_at = models.DateTimeField(_("tarih"), auto_now_add=True)

    class Meta:
        verbose_name = _("tasarım değişikliği")
        verbose_name_plural = _("tasarım değişiklikleri")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.person} {self.from_version} → {self.to_version}"
