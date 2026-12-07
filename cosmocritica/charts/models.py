"""Module-agnostic people and charts.

A :class:`Person` stores *inputs* — birth data and the UTC instant it was resolved
to. That instant is the source of truth; every module derives its own results
from it (Human Design in ``humandesign.PersonDesign``; astrology modules later).
A :class:`Chart` is something a user created and can revisit/share: one person
(personal chart) or several (composite, penta…). Module-specific results for
multi-person charts live in ``Chart.result``.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

MIN_BIRTH_DATE = "1850-04-01"
MAX_BIRTH_DATE = "2149-12-31"


class TimeAccuracy(models.TextChoices):
    EXACT = "exact", _("Kesin")
    APPROX = "approx", _("Yaklaşık")
    UNKNOWN = "unknown", _("Bilinmiyor")


class Gender(models.TextChoices):
    FEMALE = "female", _("Kadın")
    MALE = "male", _("Erkek")
    OTHER = "other", _("Diğer")


class LocalTimeStatus(models.TextChoices):
    NORMAL = "normal", _("Normal")
    AMBIGUOUS_RESOLVED = "ambiguous_resolved", _("Yaz saati belirsizliği seçimle çözüldü")
    LMT = "lmt", _("Yerel ortalama saat")
    MANUAL_OFFSET = "manual_offset", _("Elle girilen UTC farkı")


class OwnedQuerySet(models.QuerySet):
    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def owned_by(self, request):
        """Rows this browser/user may list: own account, else own anonymous visitor."""
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            return self.alive().filter(owner=user)
        visitor_id = getattr(request, "visitor_id", None)
        if visitor_id is None:
            return self.none()
        return self.alive().filter(owner__isnull=True, visitor_id=visitor_id)


class Person(models.Model):
    public_id = models.UUIDField(_("genel kimlik"), default=uuid.uuid4, unique=True, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("hesap"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="people",
    )
    visitor = models.ForeignKey(
        "activity.Visitor",
        verbose_name=_("ziyaretçi"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="people",
    )
    name = models.CharField(_("ad"), max_length=120)
    is_self = models.BooleanField(_("kendisi"), default=False)
    gender = models.CharField(_("cinsiyet"), max_length=10, choices=Gender.choices, blank=True)

    birth_date = models.DateField(_("doğum tarihi"))
    birth_time = models.TimeField(_("doğum saati"), null=True, blank=True)
    time_accuracy = models.CharField(
        _("saat doğruluğu"), max_length=10, choices=TimeAccuracy.choices, default=TimeAccuracy.EXACT
    )
    time_window_minutes = models.PositiveSmallIntegerField(_("belirsizlik (dk)"), default=0)

    city = models.ForeignKey(
        "geo.City",
        verbose_name=_("şehir"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    place_label = models.CharField(_("doğum yeri"), max_length=400)
    country_code = models.CharField(_("ülke"), max_length=2, blank=True)
    latitude = models.DecimalField(_("enlem"), max_digits=9, decimal_places=6)
    longitude = models.DecimalField(_("boylam"), max_digits=9, decimal_places=6)
    tz_name = models.CharField(_("saat dilimi"), max_length=64)
    tz_override_minutes = models.SmallIntegerField(_("elle UTC farkı (dk)"), null=True, blank=True)
    fold = models.PositiveSmallIntegerField(_("yaz saati katmanı (fold)"), default=0)

    # Resolution of local time → UTC (computed once at entry, shown to the user).
    birth_utc = models.DateTimeField(_("doğum anı (UTC)"))
    utc_offset_minutes = models.FloatField(_("UTC farkı (dk)"))
    local_time_status = models.CharField(
        _("yerel saat durumu"), max_length=20, choices=LocalTimeStatus.choices, default=LocalTimeStatus.NORMAL
    )
    tzdb_version = models.CharField(_("tzdb sürümü"), max_length=16)

    fingerprint = models.CharField(_("parmak izi"), max_length=64, db_index=True, editable=False)
    created_ip = models.GenericIPAddressField(_("oluşturan IP"), null=True, blank=True)
    created_user_agent = models.CharField(_("oluşturan tarayıcı"), max_length=512, blank=True)
    created_at = models.DateTimeField(_("oluşturulma"), default=timezone.now)
    updated_at = models.DateTimeField(_("güncellenme"), auto_now=True)
    deleted_at = models.DateTimeField(_("silinme"), null=True, blank=True)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        verbose_name = _("kişi")
        verbose_name_plural = _("kişiler")
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(owner__isnull=False) | Q(visitor__isnull=False),
                name="person_has_owner_or_visitor",
            ),
            models.CheckConstraint(
                condition=Q(birth_date__gte=MIN_BIRTH_DATE) & Q(birth_date__lte=MAX_BIRTH_DATE),
                name="person_birth_date_in_ephemeris_range",
            ),
        ]
        indexes = [
            models.Index(fields=["owner", "-created_at"], name="person_owner_idx"),
            models.Index(fields=["visitor", "-created_at"], name="person_visitor_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def local_birth(self):
        """Wall-clock birth time as entered (None if unknown)."""
        return self.birth_time


class Visibility(models.TextChoices):
    PRIVATE = "private", _("Özel")
    LINK = "link", _("Linke sahip olanlar")


class ChartStatus(models.TextChoices):
    OK = "ok", _("Hazır")
    STALE = "stale", _("Yeniden hesaplanacak")
    ERROR = "error", _("Hata")


class Chart(models.Model):
    public_id = models.UUIDField(_("genel kimlik"), default=uuid.uuid4, unique=True, editable=False)
    module = models.CharField(_("modül"), max_length=40)
    kind = models.CharField(_("tür"), max_length=40)
    title = models.CharField(_("başlık"), max_length=200)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("hesap"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="charts",
    )
    visitor = models.ForeignKey(
        "activity.Visitor",
        verbose_name=_("ziyaretçi"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="charts",
    )
    visibility = models.CharField(
        _("görünürlük"), max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    people = models.ManyToManyField(Person, through="ChartMember", related_name="charts")

    engine_version = models.CharField(_("motor sürümü"), max_length=20, blank=True)
    input_hash = models.CharField(_("girdi özeti"), max_length=64, blank=True)
    options = models.JSONField(_("seçenekler"), default=dict, blank=True)
    result = models.JSONField(_("sonuç"), default=dict, blank=True)
    status = models.CharField(_("durum"), max_length=10, choices=ChartStatus.choices, default=ChartStatus.OK)
    error = models.TextField(blank=True)

    created_ip = models.GenericIPAddressField(_("oluşturan IP"), null=True, blank=True)
    created_at = models.DateTimeField(_("oluşturulma"), default=timezone.now)
    updated_at = models.DateTimeField(_("güncellenme"), auto_now=True)
    computed_at = models.DateTimeField(_("hesaplanma"), null=True, blank=True)
    last_viewed_at = models.DateTimeField(_("son görüntülenme"), null=True, blank=True)
    view_count = models.PositiveIntegerField(_("görüntülenme"), default=0)
    deleted_at = models.DateTimeField(_("silinme"), null=True, blank=True)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        verbose_name = _("harita")
        verbose_name_plural = _("haritalar")
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(owner__isnull=False) | Q(visitor__isnull=False), name="chart_has_owner_or_visitor"
            ),
        ]
        indexes = [
            models.Index(fields=["owner", "-created_at"], name="chart_owner_idx"),
            models.Index(fields=["visitor", "-created_at"], name="chart_visitor_idx"),
            models.Index(fields=["module", "kind", "-created_at"], name="chart_kind_idx"),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        from django.urls import reverse

        return reverse("charts:detail", kwargs={"public_id": self.public_id})

    @property
    def members_ordered(self):
        return self.members.select_related("person").order_by("order")


class Role(models.TextChoices):
    SELF = "self", _("Kendim")
    PARTNER = "partner", _("Partner")
    MOTHER = "mother", _("Anne")
    FATHER = "father", _("Baba")
    CHILD = "child", _("Çocuk")
    SIBLING = "sibling", _("Kardeş")
    SPOUSE = "spouse", _("Eş")
    OTHER = "other", _("Diğer")


class ChartMember(models.Model):
    chart = models.ForeignKey(
        Chart, verbose_name=_("harita"), on_delete=models.CASCADE, related_name="members"
    )
    # RESTRICT: a person in a chart cannot be deleted on its own, but deleting the
    # account (which cascades to its charts first) removes both.
    person = models.ForeignKey(Person, on_delete=models.RESTRICT, related_name="memberships")
    role = models.CharField(_("rol"), max_length=10, choices=Role.choices, default=Role.SELF)
    label = models.CharField(_("etiket"), max_length=60, blank=True)
    order = models.PositiveSmallIntegerField(_("sıra"), default=0)

    class Meta:
        verbose_name = _("harita üyesi")
        verbose_name_plural = _("harita üyeleri")
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(fields=["chart", "order"], name="chart_member_order_unique"),
            models.UniqueConstraint(fields=["chart", "person"], name="chart_member_person_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.person} ({self.get_role_display()})"
