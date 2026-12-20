"""The reading form: topic, an optional question, reversals and the cards picked from the fan."""

from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _

from cosmocritica.core.antibot import AntiBotFormMixin

from . import labels as L
from .engine import spread
from .engine.spreads import DAILY

QUESTION_MAX = 300


def parse_picks(value: str) -> list[int] | None:
    """``"12,40,3"`` → ``[12, 40, 3]``; anything else → None (the server then deals the top cards)."""
    parts = [p.strip() for p in (value or "").split(",") if p.strip()]
    if not parts or not all(p.isdigit() for p in parts):
        return None
    return [int(p) for p in parts]


class ReadingForm(AntiBotFormMixin):
    topic = forms.ChoiceField(
        label=_("Konu"),
        choices=[(k, t.label) for k, t in L.TOPICS.items()],
        initial=L.GENERAL,
        widget=forms.RadioSelect,
    )
    question = forms.CharField(
        label=_("Sorunuz (isteğe bağlı)"),
        max_length=QUESTION_MAX,
        required=False,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": QUESTION_MAX, "autocomplete": "off"}),
        help_text=_("Ad, sağlık bilgisi gibi kişisel bilgiler yazmayın. Soru yalnızca size görünür."),
    )
    reversals = forms.BooleanField(
        label=_("Ters kartları da kullan"),
        required=False,
        initial=True,
        help_text=_("Kapatırsanız bütün kartlar düz gelir."),
    )
    picks = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, spread_key: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.spread = spread(spread_key)
        if spread_key == DAILY:
            # The card of the day is a general message: no topic or question to choose.
            del self.fields["topic"]
            del self.fields["question"]

    def clean_question(self) -> str:
        return " ".join(self.cleaned_data.get("question", "").split())

    def clean_picks(self) -> list[int] | None:
        return parse_picks(self.cleaned_data.get("picks", ""))

    @property
    def options(self) -> dict:
        """What the service needs from a valid form."""
        data = self.cleaned_data
        return {
            "topic": data.get("topic") or L.GENERAL,
            "question": data.get("question", ""),
            "reversals": bool(data.get("reversals")),
            "picks": data.get("picks"),
        }
