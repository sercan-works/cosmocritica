"""Chart forms: one person's birth data, and the personal / composite / penta flows.

Every person block either picks a saved person or enters new birth data
(:class:`~cosmocritica.charts.forms.BirthDataForm`, shared with the user panel).
"""

from __future__ import annotations

from cosmocritica.charts.forms import (
    BaseMembersFormSet,
    GroupChartForm,
    GroupMemberForm,
    PersonForm,
    format_offset,
    members_formset,
    parse_utc_offset,
)
from cosmocritica.charts.models import Role
from cosmocritica.core.antibot import AntiBotFormMixin

__all__ = [
    "CompositeFormSet",
    "GroupChartForm",
    "GroupMemberForm",
    "PentaFormSet",
    "PersonForm",
    "PersonalChartForm",
    "format_offset",
    "parse_utc_offset",
]

PENTA_DEFAULT_ROLES = (Role.MOTHER, Role.FATHER, Role.CHILD, Role.CHILD, Role.SIBLING)


class PersonalChartForm(AntiBotFormMixin, PersonForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["is_self"].initial = True


class CompositeMembersFormSet(BaseMembersFormSet):
    fallback_role = Role.PARTNER


class PentaMembersFormSet(BaseMembersFormSet):
    default_roles = PENTA_DEFAULT_ROLES


CompositeFormSet = members_formset(CompositeMembersFormSet, 2, 2, 0)
#: Three required blocks plus two optional ones (shown on demand with JavaScript).
PentaFormSet = members_formset(PentaMembersFormSet, 3, 5, 2)
