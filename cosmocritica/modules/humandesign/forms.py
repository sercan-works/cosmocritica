"""Chart forms: one person's birth data, and the personal / composite / penta flows.

Every person block either picks a saved person or enters new birth data
(:class:`~cosmocritica.charts.forms.BirthDataForm`, shared with the user panel).
"""

from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError
from django.forms import formset_factory
from django.utils.translation import gettext_lazy as _

from cosmocritica.charts.forms import BirthDataForm, format_offset, parse_utc_offset
from cosmocritica.charts.models import Person, Role
from cosmocritica.core.antibot import AntiBotFormMixin

from .services import PersonEntry

__all__ = [
    "CompositeFormSet",
    "GroupChartForm",
    "PentaFormSet",
    "PersonForm",
    "PersonalChartForm",
    "format_offset",
    "parse_utc_offset",
]

PENTA_DEFAULT_ROLES = (Role.MOTHER, Role.FATHER, Role.CHILD, Role.CHILD, Role.SIBLING)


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


class PersonalChartForm(AntiBotFormMixin, PersonForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["is_self"].initial = True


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


class CompositeMembersFormSet(BaseMembersFormSet):
    fallback_role = Role.PARTNER


class PentaMembersFormSet(BaseMembersFormSet):
    default_roles = PENTA_DEFAULT_ROLES


def _members_formset(base, minimum: int, maximum: int, extra: int):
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


CompositeFormSet = _members_formset(CompositeMembersFormSet, 2, 2, 0)
#: Three required blocks plus two optional ones (shown on demand with JavaScript).
PentaFormSet = _members_formset(PentaMembersFormSet, 3, 5, 2)


class GroupChartForm(AntiBotFormMixin, forms.Form):
    """Around a member formset: anti-bot fields and the third-party data declaration."""

    third_party_ack = forms.BooleanField(
        label=_(
            "Bu kişilerin doğum bilgilerini girmeye yetkili olduğumu ve onları Üçüncü Kişi Verisi "
            "Beyanı'nda anlatıldığı şekilde bilgilendirdiğimi beyan ederim."
        ),
        error_messages={"required": _("Devam etmek için beyanı onaylayın.")},
    )
