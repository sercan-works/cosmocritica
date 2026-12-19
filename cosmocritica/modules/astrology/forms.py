"""The natal chart form: one person's birth data (shared fields from ``charts.forms``) plus antibot."""

from __future__ import annotations

from cosmocritica.charts.forms import PersonForm
from cosmocritica.core.antibot import AntiBotFormMixin


class NatalChartForm(AntiBotFormMixin, PersonForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["is_self"].initial = True
