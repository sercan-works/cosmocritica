"""Versioned legal texts and an append-only record of consents/declarations.

KVKK distinguishes a *notice* (aydınlatma — informing, no consent needed) from
*explicit consent* (açık rıza — only for processing without another legal
basis, e.g. marketing e-mail). Both are versioned so we can always show which
text a person saw. These texts are drafts until reviewed by a lawyer.
"""

from django.conf import settings
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from cosmocritica.core.markdown import render_markdown


class DocumentKind(models.TextChoices):
    PRIVACY_NOTICE = "privacy_notice", _("KVKK Aydınlatma Metni")
    PRIVACY_POLICY = "privacy_policy", _("Gizlilik Politikası")
    COOKIE_POLICY = "cookie_policy", _("Çerez Politikası")
    TERMS = "terms", _("Kullanım Koşulları")
    MARKETING_CONSENT = "marketing_consent", _("Ticari Elektronik İleti Açık Rıza Metni")
    THIRD_PARTY = "third_party", _("Üçüncü Kişi Verisi Beyanı")
    AI_PROCESSING = "ai_processing", _("Yapay Zekâ Yorumu Açık Rıza Metni")
    AI_RECTIFY = "ai_rectify", _("Yükselen Bulucu Yapay Zekâ Açık Rıza Metni")


# Public URL slug per kind (/kvkk/<slug>/).
KIND_SLUGS = {
    DocumentKind.PRIVACY_NOTICE: "aydinlatma-metni",
    DocumentKind.PRIVACY_POLICY: "gizlilik",
    DocumentKind.COOKIE_POLICY: "cerez-politikasi",
    DocumentKind.TERMS: "kullanim-kosullari",
    DocumentKind.MARKETING_CONSENT: "acik-riza-ticari-ileti",
    DocumentKind.THIRD_PARTY: "ucuncu-kisi-beyani",
    DocumentKind.AI_PROCESSING: "acik-riza-yapay-zeka",
    DocumentKind.AI_RECTIFY: "acik-riza-yukselen-bulucu",
}
SLUG_KINDS = {slug: kind for kind, slug in KIND_SLUGS.items()}


class LegalDocument(models.Model):
    kind = models.CharField(_("tür"), max_length=24, choices=DocumentKind.choices)
    version = models.PositiveSmallIntegerField(_("sürüm"))
    title = models.CharField(_("başlık"), max_length=200)
    summary = models.CharField(
        _("kısa açıklama"),
        max_length=300,
        blank=True,
        help_text=_("Formlarda onay kutusunun yanında gösterilir."),
    )
    body_md = models.TextField(_("metin (Markdown)"))
    body_html = models.TextField(editable=False, blank=True)
    is_current = models.BooleanField(_("yürürlükte"), default=False)
    is_draft = models.BooleanField(
        _("taslak"), default=True, help_text=_("Hukuki inceleme tamamlanana kadar sayfada uyarı gösterilir.")
    )
    published_at = models.DateTimeField(_("yayın tarihi"), null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("hukuki metin")
        verbose_name_plural = _("hukuki metinler")
        ordering = ["kind", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["kind", "version"], name="legal_kind_version_unique"),
            models.UniqueConstraint(
                fields=["kind"], condition=Q(is_current=True), name="legal_single_current"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} v{self.version}"

    def save(self, *args, **kwargs):
        self.body_html = render_markdown(self.body_md)
        if self.is_current and self.published_at is None:
            self.published_at = timezone.now()
        with transaction.atomic():
            if self.is_current:
                LegalDocument.objects.filter(kind=self.kind, is_current=True).exclude(pk=self.pk).update(
                    is_current=False
                )
            super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        from django.urls import reverse

        return reverse("legal:document", kwargs={"slug": self.slug})

    @property
    def slug(self) -> str:
        return KIND_SLUGS[DocumentKind(self.kind)]


class ConsentSource(models.TextChoices):
    SIGNUP = "signup", _("Üyelik formu")
    CHART_FORM = "chart_form", _("Harita formu")
    COOKIE_BANNER = "cookie_banner", _("Çerez bildirimi")
    PANEL = "panel", _("Kullanıcı paneli")
    ADMIN = "admin", _("Yönetim paneli")


class ConsentRecord(models.Model):
    """Append-only: a withdrawal is a new row with ``granted=False``."""

    created_at = models.DateTimeField(_("zaman"), default=timezone.now)
    document = models.ForeignKey(LegalDocument, verbose_name=_("metin"), on_delete=models.PROTECT)
    kind = models.CharField(_("tür"), max_length=24, choices=DocumentKind.choices)
    granted = models.BooleanField(_("onay"), default=True)
    source = models.CharField(_("kaynak"), max_length=20, choices=ConsentSource.choices)
    visitor = models.ForeignKey(
        "activity.Visitor",
        verbose_name=_("ziyaretçi"),
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        null=True,
        blank=True,
        related_name="consents",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("kullanıcı"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="consents",
    )
    person = models.ForeignKey(
        "charts.Person",
        verbose_name=_("kişi"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="consents",
    )
    ip = models.GenericIPAddressField(_("IP"), null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = _("onay kaydı")
        verbose_name_plural = _("onay kayıtları")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "kind", "-created_at"], name="consent_user_kind_idx"),
            models.Index(fields=["visitor", "kind", "-created_at"], name="consent_visitor_kind_idx"),
        ]

    def __str__(self) -> str:
        return (
            f"{self.get_kind_display()} · {'✓' if self.granted else '✗'} · {self.created_at:%Y-%m-%d %H:%M}"
        )

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Consent records are append-only; record a new row instead.")
        self.kind = self.document.kind
        super().save(*args, **kwargs)
