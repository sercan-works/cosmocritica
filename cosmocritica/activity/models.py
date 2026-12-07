import uuid

from django.conf import settings
from django.contrib.postgres.indexes import BrinIndex
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Visitor(models.Model):
    """A browser, identified by the signed ``cc_vid`` cookie.

    Rows are created lazily — only once a visitor does something meaningful
    (creates a chart, signs up, gives consent) — so crawlers and one-hit visits
    don't flood the table. Activity logged before that still carries the id.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(_("ilk görülme"), default=timezone.now)
    last_seen_at = models.DateTimeField(_("son görülme"), default=timezone.now)
    first_ip = models.GenericIPAddressField(_("ilk IP"), null=True, blank=True)
    last_ip = models.GenericIPAddressField(_("son IP"), null=True, blank=True)
    user_agent = models.CharField(_("tarayıcı bilgisi"), max_length=512, blank=True)
    device = models.CharField(_("cihaz"), max_length=40, blank=True)
    browser = models.CharField(_("tarayıcı"), max_length=60, blank=True)
    os = models.CharField(_("işletim sistemi"), max_length=60, blank=True)
    referrer = models.URLField(_("geldiği yer"), max_length=500, blank=True)
    landing_path = models.CharField(_("giriş sayfası"), max_length=300, blank=True)
    utm_source = models.CharField(max_length=100, blank=True)
    utm_medium = models.CharField(max_length=100, blank=True)
    utm_campaign = models.CharField(max_length=100, blank=True)
    utm_term = models.CharField(max_length=100, blank=True)
    utm_content = models.CharField(max_length=100, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("kullanıcı"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="visitors",
    )
    is_blocked = models.BooleanField(_("engelli"), default=False)
    page_views = models.PositiveIntegerField(_("sayfa görüntüleme"), default=0)
    charts_created = models.PositiveIntegerField(_("oluşturulan harita"), default=0)
    owner_notes = models.TextField(_("notlar"), blank=True)

    class Meta:
        verbose_name = _("ziyaretçi")
        verbose_name_plural = _("ziyaretçiler")
        ordering = ["-last_seen_at"]

    def __str__(self) -> str:
        return f"Ziyaretçi {str(self.id)[:8]}"


class EventType(models.TextChoices):
    PAGE_VIEW = "page_view", _("Sayfa görüntüleme")
    CHART_CREATED = "chart_created", _("Harita oluşturdu")
    CHART_VIEWED = "chart_viewed", _("Harita görüntüledi")
    CHART_RECOMPUTED = "chart_recomputed", _("Harita yeniden hesaplandı")
    CHART_DELETED = "chart_deleted", _("Harita sildi")
    CHART_SHARED = "chart_shared", _("Harita paylaşımı değişti")
    CHART_FAILED = "chart_failed", _("Harita oluşturulamadı")
    FORM_INVALID = "form_invalid", _("Form hatası")
    PERSON_UPDATED = "person_updated", _("Kişi bilgisini düzenledi")
    PERSON_DELETED = "person_deleted", _("Kişiyi sildi")
    SETTINGS_CHANGED = "settings_changed", _("Hesap ayarlarını değiştirdi")
    KB_VIEWED = "kb_viewed", _("Bilgi bankası okudu")
    KB_SEARCH = "kb_search", _("Bilgi bankasında aradı")
    SIGNUP = "signup", _("Üye oldu")
    LOGIN = "login", _("Giriş yaptı")
    LOGOUT = "logout", _("Çıkış yaptı")
    LOGIN_FAILED = "login_failed", _("Başarısız giriş")
    CONSENT_GIVEN = "consent_given", _("Onay verdi")
    CONSENT_WITHDRAWN = "consent_withdrawn", _("Onayı geri çekti")
    POLICY_DENIED = "policy_denied", _("Erişim reddedildi")
    RATE_LIMITED = "rate_limited", _("Hız sınırına takıldı")
    DATA_EXPORTED = "data_exported", _("Verilerini indirdi")
    ACCOUNT_DELETED = "account_deleted", _("Hesabını sildi")


class ActivityLog(models.Model):
    created_at = models.DateTimeField(_("zaman"), default=timezone.now)
    event = models.CharField(_("olay"), max_length=32, choices=EventType.choices)
    # db_constraint=False: page views are logged with the cookie id before the
    # Visitor row exists; the join works as soon as it's created.
    visitor = models.ForeignKey(
        Visitor,
        verbose_name=_("ziyaretçi"),
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        null=True,
        blank=True,
        related_name="activity",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("kullanıcı"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity",
    )
    person = models.ForeignKey(
        "charts.Person",
        verbose_name=_("kişi"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity",
    )
    chart = models.ForeignKey(
        "charts.Chart",
        verbose_name=_("harita"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity",
    )
    object_type = models.CharField(_("nesne türü"), max_length=40, blank=True)
    object_key = models.CharField(_("nesne"), max_length=80, blank=True)
    path = models.CharField(_("adres"), max_length=500, blank=True)
    method = models.CharField(max_length=8, blank=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    ip = models.GenericIPAddressField(_("IP"), null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    referrer = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(_("ayrıntılar"), default=dict, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = _("aktivite")
        verbose_name_plural = _("aktiviteler")
        ordering = ["-created_at"]
        indexes = [
            BrinIndex(fields=["created_at"], name="activity_created_brin"),
            models.Index(fields=["visitor", "-created_at"], name="activity_visitor_idx"),
            models.Index(fields=["user", "-created_at"], name="activity_user_idx"),
            models.Index(fields=["event", "-created_at"], name="activity_event_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_event_display()} · {self.created_at:%Y-%m-%d %H:%M}"
