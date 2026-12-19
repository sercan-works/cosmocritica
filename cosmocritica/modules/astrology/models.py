"""Astrology results stored per person (the person's birth data lives in ``charts.Person``)."""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from cosmocritica.kb.models import KBText

from .labels import HOUSE_SYSTEMS, SIGNS, TEXT_BODIES, TONES


def _choices(vocabulary: dict) -> list[tuple[str, str]]:
    return [(key, term.label) for key, term in vocabulary.items()]


class PersonNatal(models.Model):
    """Cached natal chart for one person. The person's input is the truth; this is recomputable.

    Stale when ``input_hash`` (birth instant, place, house system, node mode, ephemeris,
    engine MINOR) differs from what the current engine would compute, see
    ``services.ensure_natal``.
    """

    person = models.OneToOneField(
        "charts.Person", on_delete=models.CASCADE, primary_key=True, related_name="natal"
    )
    engine_version = models.CharField(_("motor sürümü"), max_length=16)
    input_hash = models.CharField(max_length=64)
    provider = models.CharField(_("efemeris"), max_length=40)
    node_mode = models.CharField(_("düğüm"), max_length=8)
    house_system = models.CharField(_("ev sistemi"), max_length=12, choices=_choices(HOUSE_SYSTEMS))
    #: Differs from ``house_system`` when Placidus is undefined (polar latitudes) and we fell back.
    house_system_used = models.CharField(
        _("kullanılan ev sistemi"), max_length=12, choices=_choices(HOUSE_SYSTEMS), blank=True
    )
    birth_utc = models.DateTimeField(_("doğum anı (UTC)"))
    time_known = models.BooleanField(_("saat biliniyor"), default=True)
    #: Everything ``engine.compute_natal`` returned (bodies, angles, houses, aspects, balance…).
    result = models.JSONField(default=dict)
    #: For approximate/unknown birth times: which signs and houses vary across the possible window.
    uncertainty = models.JSONField(null=True, blank=True)

    # Denormalised for filtering and statistics in the admin.
    sun_sign = models.CharField(_("Güneş burcu"), max_length=12, choices=_choices(SIGNS), db_index=True)
    moon_sign = models.CharField(_("Ay burcu"), max_length=12, choices=_choices(SIGNS), db_index=True)
    asc_sign = models.CharField(
        _("yükselen"), max_length=12, choices=_choices(SIGNS), blank=True, db_index=True
    )
    time_certain = models.BooleanField(
        _("saat kesin"),
        default=True,
        help_text=_("Hayır ise doğum saati belirsiz ve Ay burcu ya da yükselen pencere içinde değişiyor."),
    )
    computed_at = models.DateTimeField(_("hesaplandı"), auto_now=True)

    class Meta:
        verbose_name = _("doğum haritası")
        verbose_name_plural = _("doğum haritaları")

    def __str__(self) -> str:
        return f"{self.person} · {self.get_sun_sign_display()}"


class TextKind(models.TextChoices):
    SIGN = "sign", _("Burç")
    BODY = "body", _("Gezegen / nokta")
    HOUSE = "house", _("Ev")
    IN_SIGN = "in_sign", _("Burçta")
    IN_HOUSE = "in_house", _("Evde")
    ELEMENT = "element", _("Element")
    MODALITY = "modality", _("Nitelik")
    ASPECT = "aspect", _("Açı türü")
    PAIR = "pair", _("İki gezegen arasındaki açı")
    MONEY = "money", _("Para ve bolluk")
    SYN_PAIR = "syn_pair", _("Sinastri · iki kişi arasındaki açı")
    SYN_HOUSE = "syn_house", _("Sinastri · öbürünün evinde")
    SYN_AREA = "syn_area", _("Sinastri · yaşam alanı")
    SYN_ALL = "syn_all", _("Sinastri · genel uyum")


#: Bullet lists the lunar-node and money texts fill (one item per line; see ``kb_keys.has_lists``).
NODE_LIST_FIELDS = ("toward", "release")


class AstroText(KBText):
    """One interpretation text the natal reading shows: a sign, a body, a house, or a body in one.

    Rows come from ``kb_structure.sync_structure()`` (keys and titles never change);
    texts are seeded from ``kb_data/*.yaml`` or written in the admin. ``key`` is built
    by ``kb_keys``.
    """

    key = models.CharField(_("anahtar"), max_length=40, unique=True, editable=False)
    kind = models.CharField(_("tür"), max_length=10, choices=TextKind, editable=False, db_index=True)
    body = models.CharField(
        _("gezegen / nokta"), max_length=12, choices=_choices(TEXT_BODIES), blank=True, editable=False
    )
    sign = models.CharField(_("burç"), max_length=12, choices=_choices(SIGNS), blank=True, editable=False)
    house = models.PositiveSmallIntegerField(_("ev"), null=True, blank=True, editable=False)
    other = models.CharField(
        _("ikinci gezegen / nokta"), max_length=12, choices=_choices(TEXT_BODIES), blank=True, editable=False
    )
    tone = models.CharField(_("açı tonu"), max_length=5, choices=_choices(TONES), blank=True, editable=False)
    order = models.PositiveIntegerField(_("sıra"), default=0, editable=False)
    #: Lunar-node and money texts: steps to lean into and habits to loosen.
    toward = models.TextField(
        _("yönelmeniz gerekenler"),
        blank=True,
        help_text=_("Ay düğümü ve para metinleri: sizi büyüten adımlar. Her satır bir madde."),
    )
    release = models.TextField(
        _("bırakmanız gerekenler"),
        blank=True,
        help_text=_(
            "Ay düğümü ve para metinleri: tanıdık ama sizi tutan alışkanlıklar. Her satır bir madde."
        ),
    )

    class Meta:
        ordering = ["order", "key"]
        verbose_name = _("yorum metni")
        verbose_name_plural = _("yorum metinleri")
