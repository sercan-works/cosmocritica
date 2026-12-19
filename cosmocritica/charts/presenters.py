"""Presentation helpers every module's chart pages share."""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.translation import gettext as _

from .forms import format_offset
from .models import LocalTimeStatus, TimeAccuracy

__all__ = ["Attr", "birth_facts"]


@dataclass
class Attr:
    """One labelled attribute: ``label: value`` where value links to the KB."""

    label: str
    value: str
    url: str = ""
    note: str = ""
    key: str = ""


def birth_facts(person) -> list[Attr]:
    """What we computed from, shown on every chart so users can check it."""
    facts = [Attr(_("Doğum tarihi"), f"{person.birth_date:%d.%m.%Y}")]
    if person.time_accuracy == TimeAccuracy.UNKNOWN:
        facts.append(Attr(_("Doğum saati"), _("bilinmiyor (öğlen 12:00 ile hesaplandı)")))
    else:
        note = ""
        if person.time_accuracy == TimeAccuracy.APPROX:
            note = _("yaklaşık, ±%(minutes)s dakika") % {"minutes": person.time_window_minutes or 60}
        facts.append(Attr(_("Doğum saati"), f"{person.birth_time:%H:%M}", note=note))
    facts.append(Attr(_("Doğum yeri"), person.place_label))
    status_note = {
        LocalTimeStatus.LMT: _("yerel ortalama saat (boylamdan hesaplandı)"),
        LocalTimeStatus.MANUAL_OFFSET: _("elle girilen UTC farkı"),
        LocalTimeStatus.AMBIGUOUS_RESOLVED: _("yaz saati geçişinde seçilen saat"),
    }.get(person.local_time_status, "")
    facts.append(
        Attr(
            _("Hesaplanan an (UTC)"),
            f"{person.birth_utc:%d.%m.%Y %H:%M} · {format_offset(person.utc_offset_minutes)}",
            note=str(status_note),
        )
    )
    return facts
