"""Cheap, invisible bot friction for public forms.

* ``website`` — a honeypot field hidden with CSS; humans leave it empty.
* ``form_ts`` — a signed render timestamp; a submit faster than
  ``COSMO_ANTIBOT_MIN_SECONDS`` or older than a day is rejected.

Neither needs JavaScript or third-party services (KVKK-friendly). A proof-of-work
challenge can be layered on later through ``policy.Decision.require_challenge``.
"""

from __future__ import annotations

import time

from django import forms
from django.conf import settings
from django.core import signing
from django.utils.translation import gettext_lazy as _

SALT = "cosmocritica.antibot"
MAX_AGE = 60 * 60 * 24
HONEYPOT = "website"
TIMESTAMP = "form_ts"


def make_timestamp(at: float | None = None) -> str:
    return signing.dumps(round(at if at is not None else time.time(), 3), salt=SALT, compress=False)


def read_timestamp(value: str) -> float | None:
    try:
        return float(signing.loads(value, salt=SALT, max_age=MAX_AGE))
    except (signing.BadSignature, TypeError, ValueError):
        return None


def _min_seconds() -> float:
    return getattr(settings, "COSMO_ANTIBOT_MIN_SECONDS", 2)


class AntiBotError(forms.ValidationError):
    pass


class AntiBotFormMixin(forms.Form):
    """Mix into any public form. ``form.bot_reason`` says why a submit was rejected."""

    website = forms.CharField(
        required=False,
        label=_("Web sitesi (boş bırakın)"),
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1", "class": "cc-hp"}),
    )
    form_ts = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bot_reason: str | None = None
        if not self.is_bound:
            self.fields[TIMESTAMP].initial = make_timestamp()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get(HONEYPOT):
            self.bot_reason = "honeypot"
        else:
            rendered = read_timestamp(cleaned.get(TIMESTAMP) or "")
            if rendered is None:
                self.bot_reason = "timestamp_invalid"
                # A human with a day-old tab can simply resubmit the re-rendered form.
                self.data = self.data.copy()
                self.data[self.add_prefix(TIMESTAMP)] = make_timestamp(time.time() - _min_seconds() - 1)
            elif time.time() - rendered < _min_seconds():
                self.bot_reason = "too_fast"
        if self.bot_reason:
            raise AntiBotError(
                _("Form doğrulanamadı. Lütfen sayfayı yenileyip tekrar deneyin."),
                code=f"antibot_{self.bot_reason}",
            )
        return cleaned


def antibot_data(seconds_ago: float = 10.0) -> dict[str, str]:
    """POST fields that pass the checks (tests, server-rendered hero forms)."""
    return {HONEYPOT: "", TIMESTAMP: make_timestamp(time.time() - seconds_ago)}
