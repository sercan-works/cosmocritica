"""Astrology forms: one person's birth data (natal, transits) and the two-person synastry form.

The birth-data fields, saved-person picker and group formset come from ``charts.forms``.
"""

from __future__ import annotations

from cosmocritica.charts.forms import BaseMembersFormSet, GroupChartForm, PersonForm, members_formset
from cosmocritica.charts.models import Role
from cosmocritica.core.antibot import AntiBotFormMixin

__all__ = ["NatalChartForm", "SynastryChartForm", "SynastryFormSet"]


class NatalChartForm(AntiBotFormMixin, PersonForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["is_self"].initial = True


class SynastryMembersFormSet(BaseMembersFormSet):
    fallback_role = Role.PARTNER


SynastryFormSet = members_formset(SynastryMembersFormSet, 2, 2, 0)
#: Anti-bot fields and the third-party data declaration around the two person blocks.
SynastryChartForm = GroupChartForm
