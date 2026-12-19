"""Birth-data forms shared by every module and by the user panel.

The place is resolved on the server: from the autocomplete's hidden city id, or by
searching the typed text when JavaScript is off. Daylight-saving problems are
reported on the time field. An ambiguous hour then shows the two possible
readings to choose from.
"""

from __future__ import annotations

import re
from datetime import date

from django import forms
from django.core.exceptions import ValidationError
from django.forms import formset_factory
from django.utils.translation import gettext_lazy as _

from cosmocritica.astro.timeutil import AmbiguousTimeError, LocalTimeError, NonexistentTimeError
from cosmocritica.core.antibot import AntiBotFormMixin
from cosmocritica.geo.models import City
from cosmocritica.geo.search import search_cities

from .models import Gender, LocalTimeStatus, Person, Role, TimeAccuracy
from .services import BirthData, PersonEntry

MIN_DATE = date(1850, 4, 1)
MAX_DATE = date(2149, 12, 31)
TIME_WINDOWS = [
    (15, _("±15 dakika")),
    (30, _("±30 dakika")),
    (60, _("±1 saat")),
    (120, _("±2 saat")),
    (240, _("±4 saat")),
]
_OFFSET_RE = re.compile(r"^(?:UTC|GMT)?\s*([+-−])?\s*(\d{1,2})(?:[:.,](\d{1,2}))?$", re.IGNORECASE)


def parse_utc_offset(value: str) -> int | None:
    """'+03:00', '3', '-2:30', 'UTC+5.5' → minutes east of UTC. Empty → None."""
    value = (value or "").strip().replace("−", "-")
    if not value:
        return None
    match = _OFFSET_RE.match(value)
    if not match:
        raise ValidationError(_("UTC farkını +03:00 biçiminde yazın."), code="offset_format")
    sign, hours, rest = match.groups()
    minutes = int(hours) * 60
    if rest:
        # "5.5" means five and a half hours; "5:30" means 30 minutes.
        minutes += round(float(f"0.{rest}") * 60) if "." in value or "," in value else int(rest)
    minutes = -minutes if sign == "-" else minutes
    if not -14 * 60 <= minutes <= 14 * 60:
        raise ValidationError(_("UTC farkı −14:00 ile +14:00 arasında olmalı."), code="offset_range")
    return minutes


def format_offset(minutes: float) -> str:
    sign = "+" if minutes >= 0 else "−"
    total = round(abs(minutes))
    return f"UTC{sign}{total // 60:02d}:{total % 60:02d}"


class BirthDataForm(forms.Form):
    """Name, birth date/time and place of one person, resolved to a UTC instant.

    A valid form leaves ``cleaned_data["birth"]`` (:class:`BirthData`) and
    ``cleaned_data["resolution"]`` for the service layer.
    """

    name = forms.CharField(
        label=_("Ad"), max_length=80, required=False, widget=forms.TextInput(attrs={"autocomplete": "off"})
    )
    birth_date = forms.DateField(
        label=_("Doğum tarihi"),
        required=False,
        input_formats=["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"],
        widget=forms.DateInput(
            attrs={"type": "date", "min": MIN_DATE.isoformat(), "max": MAX_DATE.isoformat()},
            format="%Y-%m-%d",
        ),
    )
    time_accuracy = forms.ChoiceField(
        label=_("Doğum saati ne kadar kesin?"),
        choices=[
            (TimeAccuracy.EXACT, _("Kesin")),
            (TimeAccuracy.APPROX, _("Yaklaşık")),
            (TimeAccuracy.UNKNOWN, _("Bilmiyorum")),
        ],
        initial=TimeAccuracy.EXACT,
        widget=forms.RadioSelect(attrs={"data-time-accuracy": ""}),
    )
    birth_time = forms.TimeField(
        label=_("Doğum saati"),
        required=False,
        input_formats=["%H:%M", "%H.%M", "%H:%M:%S"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    time_window = forms.TypedChoiceField(
        label=_("Olası sapma"), choices=TIME_WINDOWS, coerce=int, initial=60, required=False
    )
    place = forms.CharField(
        label=_("Doğum yeri"),
        max_length=400,
        required=False,
        help_text=_("Şehir ya da ilçe adını yazıp listeden seçin."),
        widget=forms.TextInput(
            attrs={"autocomplete": "off", "data-city-input": "", "placeholder": _("ör. İzmir")}
        ),
    )
    city_id = forms.IntegerField(required=False, widget=forms.HiddenInput(attrs={"data-city-id": ""}))
    fold = forms.TypedChoiceField(
        label=_("Hangi saat?"),
        choices=[(0, _("İlk")), (1, _("İkinci"))],
        coerce=int,
        empty_value=None,
        required=False,
        widget=forms.RadioSelect,
    )
    utc_offset = forms.CharField(
        label=_("UTC farkını elle gir (isteğe bağlı)"),
        max_length=10,
        required=False,
        help_text=_("Yalnızca kayıtlı saat dilimi doğum anındaki resmi saati yansıtmıyorsa doldurun."),
        widget=forms.TextInput(attrs={"placeholder": "+03:00", "inputmode": "text"}),
    )
    gender = forms.ChoiceField(
        label=_("Cinsiyet (isteğe bağlı)"),
        choices=[("", _("Belirtmek istemiyorum")), *Gender.choices],
        required=False,
        help_text=_("Hesapta kullanılmaz."),
    )
    is_self = forms.BooleanField(label=_("Bu benim haritam"), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fold_options = None

    @property
    def needs_fold(self) -> bool:
        """Show the "which hour?" choice: after an ambiguous-time error, or once it was answered."""
        answered = self.is_bound and self.data.get(self.add_prefix("fold")) not in (None, "")
        return self.fold_options is not None or answered

    # --- helpers ---------------------------------------------------------------------
    def _resolve_city(self, cleaned) -> City | None:
        city_id = cleaned.get("city_id")
        if city_id:
            city = City.objects.select_related("country").filter(pk=city_id).first()
            if city is not None:
                return city
        place = (cleaned.get("place") or "").strip()
        if not place:
            return None
        matches = search_cities(place, limit=1)
        return matches[0] if matches else None

    def _require(self, cleaned, *names) -> None:
        for name in names:
            if not cleaned.get(name) and name not in self.errors:
                self.add_error(name, ValidationError(_("Bu alan gerekli."), code="required"))

    def clean(self):
        cleaned = super().clean()
        self.clean_birth(cleaned)
        return cleaned

    def clean_birth(self, cleaned) -> None:
        accuracy = cleaned.get("time_accuracy") or TimeAccuracy.EXACT
        self._require(cleaned, "name", "birth_date", "place")
        if accuracy != TimeAccuracy.UNKNOWN:
            self._require(cleaned, "birth_time")
        birth_date = cleaned.get("birth_date")
        if birth_date and not MIN_DATE <= birth_date <= MAX_DATE:
            self.add_error("birth_date", _("Tarih 01.04.1850 ile 31.12.2149 arasında olmalı."))
        try:
            offset = parse_utc_offset(cleaned.get("utc_offset", ""))
        except ValidationError as exc:
            self.add_error("utc_offset", exc)
            offset = None
        city = None
        if cleaned.get("place") or cleaned.get("city_id"):
            city = self._resolve_city(cleaned)
            if city is None:
                self.add_error("place", _("Bu yeri bulamadık. Yakındaki daha büyük bir şehri deneyin."))
        if self.errors:
            return

        data = BirthData(
            name=" ".join(cleaned["name"].split()),
            birth_date=birth_date,
            birth_time=cleaned.get("birth_time") if accuracy != TimeAccuracy.UNKNOWN else None,
            place_label=city.display_name,
            latitude=city.latitude,
            longitude=city.longitude,
            tz_name=city.timezone,
            country_code=city.country_id,
            city_id=city.pk,
            time_accuracy=accuracy,
            time_window_minutes=(cleaned.get("time_window") or 60) if accuracy == TimeAccuracy.APPROX else 0,
            tz_override_minutes=offset,
            fold=cleaned.get("fold"),
            gender=cleaned.get("gender", ""),
            is_self=bool(cleaned.get("is_self")),
        )
        try:
            resolution = data.resolve()
        except AmbiguousTimeError as exc:
            self.fold_options = [
                {
                    "value": opt.fold,
                    "label": _("%(which)s %(time)s (%(offset)s%(dst)s)")
                    % {
                        "which": _("İlk") if opt.fold == 0 else _("İkinci"),
                        "time": data.effective_time.strftime("%H:%M"),
                        "offset": format_offset(opt.offset_minutes),
                        "dst": _(", yaz saati") if opt.is_dst else "",
                    },
                }
                for opt in exc.options
            ]
            self.fields["fold"].choices = [(o["value"], o["label"]) for o in self.fold_options]
            self.add_error("birth_time", ValidationError(str(exc), code="ambiguous_time"))
            return
        except NonexistentTimeError as exc:
            self.add_error("birth_time", ValidationError(str(exc), code="nonexistent_time"))
            return
        except LocalTimeError as exc:
            self.add_error("place", ValidationError(str(exc), code="timezone"))
            return
        cleaned["birth"] = data
        cleaned["resolution"] = resolution
        cleaned["place_label"] = city.display_name


def person_initial(person: Person) -> dict:
    """A saved person's inputs as form initial data (for the edit form)."""
    return {
        "name": person.name,
        "birth_date": person.birth_date,
        "time_accuracy": person.time_accuracy,
        "birth_time": person.birth_time,
        "time_window": person.time_window_minutes or 60,
        "place": person.place_label,
        "city_id": person.city_id,
        # Only an explicit answer to the DST question is an input; otherwise fold is derived.
        "fold": person.fold if person.local_time_status == LocalTimeStatus.AMBIGUOUS_RESOLVED else None,
        "utc_offset": format_offset(person.tz_override_minutes)[3:]
        if person.tz_override_minutes is not None
        else "",
        "gender": person.gender,
        "is_self": person.is_self,
    }


class PersonEditForm(BirthDataForm):
    """Correct a saved person's birth data from the panel (results are recomputed)."""

    def __init__(self, *args, person: Person, **kwargs):
        kwargs.setdefault("initial", person_initial(person))
        super().__init__(*args, **kwargs)
        self.person = person
        self.fields["is_self"].label = _("Bu kişi benim")


class PersonForm(BirthDataForm):
    """Birth data for one person (used alone, or as a formset member), or a saved person."""

    saved = forms.ChoiceField(label=_("Kayıtlı kişi"), required=False)
    field_order = ["saved"]

    def __init__(self, *args, people=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.people: list[Person] = list(people or [])
        self.fields["saved"].choices = [("", _("— Yeni kişi gir —"))] + [
            (str(p.public_id), f"{p.name} · {p.birth_date:%d.%m.%Y}") for p in self.people
        ]
        if not self.people:
            self.fields["saved"].widget = forms.HiddenInput()

    def clean(self):
        cleaned = super(BirthDataForm, self).clean()
        saved_id = cleaned.get("saved")
        if saved_id:
            person = next((p for p in self.people if str(p.public_id) == saved_id), None)
            if person is None:
                self.add_error("saved", _("Bu kişi bulunamadı."))
            cleaned["entry_saved"] = person
            return cleaned
        self.clean_birth(cleaned)
        return cleaned

    def entry(self) -> PersonEntry:
        cd = self.cleaned_data
        return PersonEntry(
            saved=cd.get("entry_saved"),
            data=cd.get("birth"),
            resolution=cd.get("resolution"),
            role=cd.get("role", ""),
        )

    def identity(self) -> str | None:
        """Same value for two blocks that describe the same person (duplicate check)."""
        cd = getattr(self, "cleaned_data", {})
        if cd.get("entry_saved") is not None:
            return cd["entry_saved"].fingerprint
        if cd.get("birth") is not None:
            return cd["birth"].fingerprint()
        return None


# --- group charts (two or more people) --------------------------------------------


class GroupMemberForm(PersonForm):
    role = forms.ChoiceField(label=_("Rolü"), choices=Role.choices, initial=Role.OTHER, required=False)

    def entry(self, fallback_role: str = Role.OTHER) -> PersonEntry:
        cd = self.cleaned_data
        saved, birth = cd.get("entry_saved"), cd.get("birth")
        is_self = saved.is_self if saved is not None else bool(birth and birth.is_self)
        return PersonEntry(
            saved=saved,
            data=birth,
            resolution=cd.get("resolution"),
            role=cd.get("role") or (Role.SELF if is_self else fallback_role),
        )


class BaseMembersFormSet(forms.BaseFormSet):
    default_roles: tuple[str, ...] = ()
    #: Role for members whose form has no role field (composite) and who aren't "me".
    fallback_role: str = Role.OTHER

    def __init__(self, *args, people=None, **kwargs):
        self.people = list(people or [])
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        kwargs = {**super().get_form_kwargs(index), "people": self.people}
        if index is not None and index < len(self.default_roles):
            kwargs["initial"] = {"role": self.default_roles[index]}
        return kwargs

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen: set[str] = set()
        for form in self.forms:
            identity = form.identity()
            if identity is None:
                continue
            if identity in seen:
                raise ValidationError(_("Aynı kişi iki kez eklenmiş."), code="duplicate_person")
            seen.add(identity)

    def entries(self) -> list[PersonEntry]:
        return [form.entry(self.fallback_role) for form in self.forms if form.identity() is not None]


def members_formset(base, minimum: int, maximum: int, extra: int):
    return formset_factory(
        GroupMemberForm,
        formset=base,
        extra=extra,
        min_num=minimum,
        max_num=maximum,
        absolute_max=maximum,
        validate_min=True,
        validate_max=True,
    )


class GroupChartForm(AntiBotFormMixin, forms.Form):
    """Around a member formset: anti-bot fields and the third-party data declaration."""

    third_party_ack = forms.BooleanField(
        label=_(
            "Bu kişilerin doğum bilgilerini girmeye yetkili olduğumu ve onları Üçüncü Kişi Verisi "
            "Beyanı'nda anlatıldığı şekilde bilgilendirdiğimi beyan ederim."
        ),
        error_messages={"required": _("Devam etmek için beyanı onaylayın.")},
    )
