"""Forms of the rising-sign finder: the start (person + pre-check), one memory, one answer."""

from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from cosmocritica.charts.forms import MAX_DATE, MIN_DATE, PersonForm
from cosmocritica.core.antibot import AntiBotFormMixin

from ..engine import rectification as R
from . import texts as T
from .services import event_days


class StartForm(AntiBotFormMixin, PersonForm):
    document_time = forms.BooleanField(
        label=_("Doğum belgemde ya da hastane kaydımda doğum saati yazıyor"), required=False
    )
    date_uncertain = forms.BooleanField(
        label=_("Doğum tarihimden emin değilim (ör. nüfusa geç yazıldım)"), required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["is_self"].initial = True
            self.fields["time_accuracy"].initial = "unknown"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("document_time"):
            self.add_error(
                "document_time",
                ValidationError(
                    _("Saat belgede yazıyorsa bu araca gerek yok: doğum haritanı o saatle çıkarabilirsin."),
                    code="time_documented",
                ),
            )
        return cleaned


def _choices(labels: dict, blank: str | None = None) -> list[tuple[str, str]]:
    out = list(labels.items())
    return [("", blank), *out] if blank is not None else out


class AnchorForm(forms.Form):
    """One remembered fact. Without JavaScript every field shows; unused ones are ignored."""

    moment = forms.ChoiceField(label=_("Hatırlanan ne?"), choices=_choices(T.MOMENTS), initial="birth")
    relation = forms.ChoiceField(label=_("Ne zaman?"), choices=_choices(T.RELATIONS), initial="after")
    mark = forms.ChoiceField(
        label=_("Hangi vakit?"), choices=_choices(T.MARKS, _("— Seçin —")), required=False
    )
    clock = forms.TimeField(
        label=_("Saat"),
        required=False,
        input_formats=["%H:%M", "%H.%M"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    until = forms.ChoiceField(
        label=_("İkinci vakit"), choices=_choices(T.MARKS, _("— Seçin —")), required=False
    )
    until_clock = forms.TimeField(
        label=_("İkinci saat"),
        required=False,
        input_formats=["%H:%M", "%H.%M"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    day_part = forms.ChoiceField(
        label=_("Günün hangi bölümü?"), choices=_choices(T.DAY_PARTS, _("— Seçin —")), required=False
    )
    teller = forms.ChoiceField(label=_("Bunu kim anlattı?"), choices=_choices(T.TELLERS), initial="mother")
    channel = forms.ChoiceField(
        label=_("Haber nasıl geldi?"), choices=_choices(T.CHANNELS), initial="unknown", required=False
    )

    def clean(self):
        cd = super().clean()
        relation = cd.get("relation")
        if not relation:
            return cd
        data = {
            "key": "new",
            "relation": relation,
            "moment": cd.get("moment") or "birth",
            "teller": cd.get("teller") or "family",
        }
        if data["moment"] == "news":
            data["channel"] = cd.get("channel") or "unknown"
        if relation == "during":
            if not cd.get("day_part"):
                self.add_error("day_part", _("Günün bölümünü seçin."))
                return cd
            data["day_part"] = cd["day_part"]
        else:
            if not cd.get("mark"):
                self.add_error("mark", _("Bir vakit seçin."))
                return cd
            data["mark"] = cd["mark"]
            if cd["mark"] == "clock":
                if cd.get("clock") is None:
                    self.add_error("clock", _("Saati yazın."))
                    return cd
                data["clock"] = cd["clock"]
            if relation == "between":
                if not cd.get("until"):
                    self.add_error("until", _("“Arasında” için ikinci vakti de seçin."))
                    return cd
                data["until"] = cd["until"]
                if cd["until"] == "clock":
                    if cd.get("until_clock") is None:
                        self.add_error("until_clock", _("İkinci saati yazın."))
                        return cd
                    data["until_clock"] = cd["until_clock"]
        cd["anchor"] = R.Anchor.from_dict(data)
        return cd


class AnswerForm(forms.Form):
    option = forms.ChoiceField(widget=forms.RadioSelect, error_messages={"required": _("Bir cevap seçin.")})

    def __init__(self, *args, question: R.Question, **kwargs):
        super().__init__(*args, **kwargs)
        self.question = question
        wording = T.QUESTIONS[question.key]
        self.fields["option"].label = wording["text"]
        self.fields["option"].choices = [
            *((o.key, wording["options"][o.key]) for o in question.options),
            (R.SKIP, T.SKIP_LABEL),
        ]


class RelativeForm(forms.Form):
    """A relative from the person's saved people, or just a birth date (and maybe a time)."""

    kin = forms.ChoiceField(label=_("Kim?"), choices=_choices(T.KIN), initial="mother")
    saved = forms.ChoiceField(label=_("Kayıtlı kişilerinden seç"), required=False)
    birth_date = forms.DateField(
        label=_("Doğum tarihi"),
        required=False,
        input_formats=["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"],
        widget=forms.DateInput(
            attrs={"type": "date", "min": MIN_DATE.isoformat(), "max": MAX_DATE.isoformat()},
            format="%Y-%m-%d",
        ),
    )
    birth_time = forms.TimeField(
        label=_("Doğum saati (biliyorsan)"),
        required=False,
        input_formats=["%H:%M", "%H.%M"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )

    def __init__(self, *args, people=(), own_birth_date=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.people = list(people)
        self.own_birth_date = own_birth_date
        self.fields["saved"].choices = [("", _("— Tarihi kendim yazacağım —"))] + [
            (str(p.public_id), f"{p.name} · {p.birth_date:%d.%m.%Y}") for p in self.people
        ]
        if not self.people:
            self.fields["saved"].widget = forms.HiddenInput()

    def clean(self):
        cd = super().clean()
        saved = cd.get("saved")
        if saved:
            person = next((p for p in self.people if str(p.public_id) == saved), None)
            if person is None:
                self.add_error("saved", _("Bu kişi bulunamadı."))
                return cd
            cd["person"] = person
            born, field = person.birth_date, "saved"
        else:
            born, field = cd.get("birth_date"), "birth_date"
            if born is None:
                if "birth_date" not in self.errors:
                    self.add_error("birth_date", _("Doğum tarihini yazın ya da kayıtlı bir kişi seçin."))
                return cd
            if not MIN_DATE <= born <= MAX_DATE:
                self.add_error("birth_date", _("Bu tarih hesaplanabilen aralığın (1850–2149) dışında."))
                return cd
        kin, own = cd.get("kin"), self.own_birth_date
        if own is not None and kin:
            who = T.KIN_YOURS[kin]
            if kin in {"mother", "father"} and born >= own:
                self.add_error(
                    field, _("%(who)s senden önce doğmuş olmalı; tarihi kontrol et.") % {"who": who}
                )
            elif kin == "child" and born <= own:
                self.add_error(
                    field, _("%(who)s senden sonra doğmuş olmalı; tarihi kontrol et.") % {"who": who}
                )
        return cd


class EventForm(forms.Form):
    """A life or family event, dated as precisely as the person knows: year, month, day."""

    kind = forms.ChoiceField(label=_("Ne oldu?"))
    year = forms.IntegerField(
        label=_("Yıl"),
        min_value=MIN_DATE.year,
        error_messages={"required": _("En azından yılı yazın.")},
        widget=forms.NumberInput(attrs={"inputmode": "numeric", "placeholder": _("ör. 2014")}),
    )
    month = forms.TypedChoiceField(
        label=_("Ay (biliyorsan)"),
        coerce=int,
        empty_value=None,
        required=False,
    )
    day = forms.IntegerField(
        label=_("Gün (biliyorsan)"),
        min_value=1,
        max_value=31,
        required=False,
        widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
    )

    def __init__(self, *args, own_birth_date=None, today=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.own_birth_date = own_birth_date
        self.today = today
        self.fields["kind"].choices = [(group, list(kinds.items())) for group, kinds in T.EVENT_GROUPS]
        self.fields["month"].choices = [("", _("— Bilmiyorum —"))] + [
            (i, name) for i, name in enumerate(T.MONTHS, start=1)
        ]

    def clean(self):
        cd = super().clean()
        year, month, day = cd.get("year"), cd.get("month"), cd.get("day")
        if year is None or any(f in self.errors for f in ("month", "day")):
            return cd
        if day and not month:
            self.add_error("month", _("Günü yazdıysan ayı da seç."))
            return cd
        try:
            first, last = event_days({"year": year, "month": month, "day": day})
        except ValueError:
            self.add_error("day", _("Böyle bir tarih yok."))
            return cd
        if self.today is not None and first > self.today:
            self.add_error("year", _("Gelecekteki bir tarih olamaz."))
        elif self.own_birth_date is not None and last <= self.own_birth_date:
            self.add_error("year", _("Olay doğumundan sonra olmalı."))
        return cd


class AIConsentForm(forms.Form):
    """The once-per-session consent to the Claude layer (legal: ``ai_rectify``)."""

    ai_consent = forms.BooleanField(required=False)

    def __init__(self, *args, consented: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.consented = consented

    def clean_ai_consent(self):
        value = self.cleaned_data.get("ai_consent")
        if not self.consented and not value:
            raise ValidationError(
                _("Claude’u kullanmak için açık rıza kutusunu işaretlemen gerekiyor."), code="consent"
            )
        return value


class StoryForm(AIConsentForm):
    """A birth story in the person's own words, for Claude to read into anchors."""

    MIN_CHARS = 10

    story = forms.CharField(
        label=_("Hikâyen"),
        strip=True,
        error_messages={"required": _("Önce hikâyeni yaz.")},
        widget=forms.Textarea(
            attrs={
                "rows": 5,
                "placeholder": _(
                    "ör. Annem sancıların sabah ezanıyla başladığını anlatır. Babama haber ikindi "
                    "ezanından biraz sonra gelmiş, hastanenin kapısında bekliyormuş."
                ),
            }
        ),
    )

    def __init__(self, *args, max_chars: int = 1500, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_chars = max_chars
        self.fields["story"].widget.attrs["maxlength"] = str(max_chars)

    def clean_story(self):
        story = self.cleaned_data["story"]
        if len(story) < self.MIN_CHARS:
            raise ValidationError(_("Biraz daha ayrıntı yaz: en az birkaç kelime."), code="short")
        if len(story) > self.max_chars:
            raise ValidationError(
                _("Hikâye en fazla %(n)s karakter olabilir.") % {"n": self.max_chars}, code="long"
            )
        return story
