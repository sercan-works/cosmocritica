"""A conversation opened from a chart page: the chart, its people and a question ready to send.

The chart page links to the assistant with ``?harita=<public id>``. The question goes into the
message box, where it can be edited; the people's ids go into the first message's context, so
Claude opens the right charts without guessing from names.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from cosmocritica.charts.models import Chart, Person

HUMAN_DESIGN, ASTROLOGY = "humandesign", "astrology"

#: (module, kind) → what the chart is called.
KINDS = {
    (HUMAN_DESIGN, "personal"): gettext_noop("Human Design haritası"),
    (HUMAN_DESIGN, "composite"): gettext_noop("Human Design ilişki haritası"),
    (HUMAN_DESIGN, "penta"): gettext_noop("Human Design penta"),
    (ASTROLOGY, "natal"): gettext_noop("Doğum haritası"),
    (ASTROLOGY, "synastry"): gettext_noop("Sinastri"),
}


#: (module, kind) → the question put in the message box.
QUESTIONS = {
    (HUMAN_DESIGN, "personal"): gettext_noop(
        "%(names)s için Human Design haritasını incele: tip, strateji, otorite, profil, tanımlı "
        "merkezler ve kanallar. Bunlar günlük hayatta nasıl kendini gösterir?"
    ),
    (HUMAN_DESIGN, "composite"): gettext_noop(
        "%(names)s arasındaki Human Design ilişkisini incele: birlikte tanımlanan kanallar ve "
        "merkezler, birbirlerini nerede tamamlıyor, nerede zorluyorlar?"
    ),
    (HUMAN_DESIGN, "penta"): gettext_noop(
        "%(names)s grubunun Human Design penta dinamiğini incele: grubun güçlü yanları, boş kalan "
        "roller ve birlikte nasıl daha iyi çalışabilirler?"
    ),
    (ASTROLOGY, "natal"): gettext_noop(
        "%(names)s için doğum haritasını incele: Güneş, Ay ve yükselen, öne çıkan açılar, ev "
        "vurguları ve haritanın genel teması."
    ),
    (ASTROLOGY, "synastry"): gettext_noop(
        "%(names)s arasındaki sinastriyi incele: uyumlu ve zorlayıcı açılar, ev yerleşimleri ve "
        "ilişkinin genel teması."
    ),
}


def supports(chart: Chart) -> bool:
    return (chart.module, chart.kind) in KINDS


@dataclass(frozen=True)
class Focus:
    chart: Chart
    people: tuple[Person, ...]

    @property
    def kind_label(self) -> str:
        return _(KINDS[self.chart.module, self.chart.kind])

    @property
    def names(self) -> str:
        names = [p.name for p in self.people]
        if len(names) < 2:
            return "".join(names)
        return _("%(rest)s ve %(last)s") % {"rest": ", ".join(names[:-1]), "last": names[-1]}

    @property
    def label(self) -> str:
        return f"{self.names} · {self.kind_label}"

    @property
    def question(self) -> str:
        return _(QUESTIONS[self.chart.module, self.chart.kind]) % {"names": self.names}

    def context(self) -> str:
        """For the first message's context block (never shown to the user)."""
        people = "; ".join(f"{p.name} (person_id: {p.public_id})" for p in self.people)
        return f"Bu sohbet sitedeki bir harita sayfasından açıldı: {self.kind_label}. Kişiler: {people}."


def for_chart(user, raw_id) -> Focus | None:
    """The asking account's own chart of a kind the assistant reads, else None."""
    try:
        public_id = uuid.UUID(str(raw_id))
    except ValueError:
        return None
    chart = Chart.objects.alive().filter(owner=user, public_id=public_id).first()
    if chart is None or not supports(chart):
        return None
    people = tuple(
        m.person
        for m in chart.members_ordered
        if m.person.deleted_at is None and m.person.owner_id == user.pk
    )
    return Focus(chart, people) if people else None
