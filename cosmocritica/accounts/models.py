from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .managers import UserManager


class User(AbstractBaseUser, PermissionsMixin):
    """Email-identified user. There is no username anywhere in the platform."""

    email = models.EmailField(_("e-posta"), max_length=254, unique=True)
    display_name = models.CharField(_("görünen ad"), max_length=120, blank=True)
    is_active = models.BooleanField(_("aktif"), default=True)
    is_staff = models.BooleanField(_("yönetici"), default=False)
    date_joined = models.DateTimeField(_("katılma tarihi"), default=timezone.now)
    last_seen_at = models.DateTimeField(_("son görülme"), null=True, blank=True)
    preferred_language = models.CharField(_("dil"), max_length=8, default="tr")
    marketing_opt_in = models.BooleanField(_("pazarlama izni"), default=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        verbose_name = _("kullanıcı")
        verbose_name_plural = _("kullanıcılar")
        constraints = [models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique")]

    def __str__(self) -> str:
        return self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    def get_short_name(self) -> str:
        return self.display_name or self.email.split("@")[0]

    def get_full_name(self) -> str:
        return self.display_name or self.email
