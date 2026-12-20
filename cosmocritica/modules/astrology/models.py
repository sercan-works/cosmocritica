"""Astrology results stored per person (the person's birth data lives in ``charts.Person``)."""

from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone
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
    TR_PAIR = "tr_pair", _("Transit · gezegen doğum haritanıza")
    TR_SIGN = "tr_sign", _("Transit · Ay’ın burcu")
    TR_HOUSE = "tr_house", _("Transit · evlerinizde")
    SKY = "sky", _("Gökyüzü olayı")
    DAY = "day", _("Günün tonu")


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


class RectificationStatus(models.TextChoices):
    STORY = "story", _("Doğum hikâyesi")
    FAMILY = "family", _("Aile tarihleri")
    EVENTS = "events", _("Hayat olayları")
    QUESTIONS = "questions", _("Sorular")
    DONE = "done", _("Sonuç")


class Rectification(models.Model):
    """One "find my rising sign" session: what the person told us, and what it pointed to.

    It belongs to whoever owns the person (so claiming people on login carries sessions
    along). The engine re-scores ``anchors`` and ``answers`` on every step; ``report``
    keeps the last result. In a calibration session the person's birth time is known,
    hidden from the engine and compared at the end (the ``true_*`` columns).
    """

    public_id = models.UUIDField(_("genel kimlik"), default=uuid.uuid4, unique=True, editable=False)
    person = models.ForeignKey(
        "charts.Person", verbose_name=_("kişi"), on_delete=models.CASCADE, related_name="rectifications"
    )
    status = models.CharField(
        _("adım"), max_length=10, choices=RectificationStatus.choices, default=RectificationStatus.STORY
    )
    calibration = models.BooleanField(
        _("deneme"), default=False, help_text=_("Saat biliniyor; hesaba katılmadan sonuçla karşılaştırılır.")
    )
    date_uncertain = models.BooleanField(_("tarih belirsiz"), default=False)
    #: Birth-story anchors (``Anchor.to_dict()``), in the order given.
    anchors = models.JSONField(_("doğum hikâyesi"), default=list, blank=True)
    #: ``[{"question": key, "option": key}]`` in the order asked; ``"skip"`` for "I don't know".
    answers = models.JSONField(_("cevaplar"), default=list, blank=True)
    #: Relatives as the engine needs them: kinship and computed point positions only
    #: (``Relative.to_dict``, plus ``time_known`` and the saved person's id if picked).
    #: Their birth dates, names and places are not stored: they are third parties' data.
    relatives = models.JSONField(_("aile"), default=list, blank=True)
    #: ``[{"key", "kind", "year", "month", "day"}]``: life and family events, the date as
    #: precisely as the person knows it (month and day may be null). Kept to re-score.
    events = models.JSONField(_("hayat olayları"), default=list, blank=True)
    report = models.JSONField(_("son sonuç"), default=dict, blank=True)
    engine_version = models.CharField(_("motor sürümü"), max_length=16, blank=True)
    stop_reason = models.CharField(_("bitiş nedeni"), max_length=12, blank=True)

    predicted_sign = models.CharField(
        _("öne çıkan yükselen"), max_length=12, choices=_choices(SIGNS), blank=True
    )
    true_sign = models.CharField(_("gerçek yükselen"), max_length=12, choices=_choices(SIGNS), blank=True)
    true_share = models.FloatField(_("gerçek yükselenin payı"), null=True, blank=True)
    true_rank = models.PositiveSmallIntegerField(_("gerçek yükselenin sırası"), null=True, blank=True)

    applied_at = models.DateTimeField(_("haritaya uygulandı"), null=True, blank=True)
    #: When the person turned on the Claude layer for this session (legal: ``ai_rectify``).
    ai_consent_at = models.DateTimeField(_("yapay zekâ onayı"), null=True, blank=True)
    #: The Claude layer's output, never the story text itself: ``proposals`` (anchors read
    #: from the story, waiting for the person's yes), ``accepted`` (anchor keys that came
    #: from them), ``explanation`` (text + the report it explains), ``calls`` and ``usage``.
    ai = models.JSONField(_("yapay zekâ"), default=dict, blank=True)
    created_at = models.DateTimeField(_("oluşturulma"), default=timezone.now)
    updated_at = models.DateTimeField(_("güncellenme"), auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("yükselen bulma")
        verbose_name_plural = _("yükselen bulma oturumları")
        permissions = [("use_rectify_ai", _("Yükselen bulucuda yapay zekâ desteğini kullanabilir"))]

    def __str__(self) -> str:
        return f"{self.person} · {self.get_status_display()}"


class TuningSource(models.TextChoices):
    CALIBRATION = "calibration", _("Deneme verisinden")
    MANUAL = "manual", _("Elle")


class RectificationTuning(models.Model):
    """Weights and switched-off questions for the rising-sign finder.

    At most one row is active; with none, every weight is 1 and every question is asked.
    ``rectify_calibrate`` adds an inactive row fitted on the trial sessions; the owner
    reviews it in the admin and activates it (or writes one by hand).
    """

    name = models.CharField(_("ad"), max_length=80)
    source = models.CharField(
        _("kaynak"), max_length=12, choices=TuningSource.choices, default=TuningSource.MANUAL
    )
    is_active = models.BooleanField(_("etkin"), default=False)
    #: ``{"anchor", "family", "event", "question"}`` → multiplier in [0, 3] (``tuning.KINDS``).
    weights = models.JSONField(_("ağırlıklar"), default=dict, blank=True)
    #: Question keys no longer asked (answers already given still count).
    disabled_questions = models.JSONField(_("kapalı sorular"), default=list, blank=True)
    sessions = models.PositiveIntegerField(_("deneme oturumu"), default=0)
    engine_version = models.CharField(_("motor sürümü"), max_length=16, blank=True)
    #: Log scores in bits per session: ``prior``, ``start``, ``fitted``, ``cv_gain``, ``enough``.
    scores = models.JSONField(_("skorlar"), default=dict, blank=True)
    note = models.TextField(_("not"), blank=True)
    created_at = models.DateTimeField(_("oluşturulma"), default=timezone.now)
    activated_at = models.DateTimeField(_("etkinleştirilme"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("yükselen bulucu ayarı")
        verbose_name_plural = _("yükselen bulucu ayarları")
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"], condition=models.Q(is_active=True), name="rectify_one_active_tuning"
            )
        ]

    def __str__(self) -> str:
        return self.name
