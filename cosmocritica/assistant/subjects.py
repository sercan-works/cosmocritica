"""Whose chart a tool computes: a saved person of the asking account, or birth data typed in chat.

Saved people go through the modules' own services (``ensure_natal`` / ``ensure_design``), so
the assistant reads the same stored results the site shows. Birth data typed in chat builds an
unsaved :class:`~cosmocritica.charts.models.Person` and is computed in memory, never stored.
A :class:`Subjects` cache lives for one message, so the same person is computed once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from uuid import UUID

from cosmocritica.astro.timeutil import AmbiguousTimeError, LocalTimeError, NonexistentTimeError
from cosmocritica.charts.models import MAX_BIRTH_DATE, MIN_BIRTH_DATE, Person, TimeAccuracy
from cosmocritica.charts.services import BirthData, birth_fields
from cosmocritica.geo.models import City
from cosmocritica.modules.astrology import services as astro
from cosmocritica.modules.astrology.models import PersonNatal
from cosmocritica.modules.humandesign import services as hd
from cosmocritica.modules.humandesign.models import PersonDesign


class ToolError(Exception):
    """A problem Claude can act on (wrong id, missing data); its text goes back as the tool result."""


@dataclass(frozen=True)
class Birth:
    """Birth data as a tool received it (already type-checked)."""

    birth_date: date
    city_id: int
    birth_time: time | None = None
    time_accuracy: str = TimeAccuracy.EXACT
    time_window_minutes: int = 0
    name: str = ""
    dst_fold: int | None = None


@dataclass
class Subject:
    label: str
    person: Person
    saved: bool
    _natal: PersonNatal | None = field(default=None, repr=False)
    _design: PersonDesign | None = field(default=None, repr=False)

    @property
    def time_known(self) -> bool:
        return self.person.time_accuracy != TimeAccuracy.UNKNOWN

    @property
    def time_accuracy(self) -> str:
        return str(self.person.time_accuracy)

    def natal(self) -> PersonNatal:
        if self._natal is None:
            if self.saved:
                self._natal, _changed = astro.ensure_natal(self.person)
            else:
                self._natal = PersonNatal(**astro.compute_natal_fields(self.person))
        return self._natal

    def design(self) -> PersonDesign:
        if self._design is None:
            if self.saved:
                self._design, _changed = hd.ensure_design(self.person)
            else:
                self._design = PersonDesign(**hd.compute_design_fields(self.person))
        return self._design


def _birth_person(birth: Birth) -> Person:
    if not (date.fromisoformat(MIN_BIRTH_DATE) <= birth.birth_date <= date.fromisoformat(MAX_BIRTH_DATE)):
        raise ToolError(f"Doğum tarihi {MIN_BIRTH_DATE} ile {MAX_BIRTH_DATE} arasında olmalı.")
    city = City.objects.filter(pk=birth.city_id).first()
    if city is None:
        raise ToolError("Bu city_id ile bir şehir yok; önce find_city ile şehri bulun.")
    accuracy = birth.time_accuracy if birth.birth_time is not None else TimeAccuracy.UNKNOWN
    data = BirthData(
        name=birth.name or "Kişi",
        birth_date=birth.birth_date,
        birth_time=birth.birth_time,
        place_label=city.display_name,
        latitude=city.latitude,
        longitude=city.longitude,
        tz_name=city.timezone,
        country_code=city.country_id or "",
        city_id=city.pk,
        time_accuracy=accuracy,
        time_window_minutes=birth.time_window_minutes if accuracy == TimeAccuracy.APPROX else 0,
        fold=birth.dst_fold,
    )
    try:
        resolution = data.resolve()
    except AmbiguousTimeError as exc:
        raise ToolError(
            "Bu yerel saat yaz saati geçişinde iki kez yaşanmış. Kişiye hangisi olduğunu sorun ve "
            "dst_fold ile belirtin: 0 = ilk (yaz saati), 1 = ikinci (kış saati)."
        ) from exc
    except NonexistentTimeError as exc:
        raise ToolError(
            f"Bu yerel saat yaz saati geçişinde hiç yaşanmamış (saatler ileri alındı). "
            f"Olası doğru saat: {exc.suggestion:%H:%M}. Kişiyle doğrulayın."
        ) from exc
    except LocalTimeError as exc:
        raise ToolError(str(exc)) from exc
    return Person(**birth_fields(data, resolution))


class Subjects:
    """Resolves and caches the people one message works with."""

    def __init__(self, user) -> None:
        self.user = user
        self._cache: dict[tuple, Subject] = {}

    def people(self):
        return Person.objects.alive().filter(owner=self.user)

    def saved(self, person_id: UUID) -> Subject:
        key = ("saved", person_id)
        if key not in self._cache:
            person = self.people().filter(public_id=person_id).first()
            if person is None:
                raise ToolError("Bu kimlikle kayıtlı bir kişiniz yok; list_people ile kimliği kontrol edin.")
            self._cache[key] = Subject(person.name, person, saved=True)
        return self._cache[key]

    def birth(self, birth: Birth) -> Subject:
        key = ("birth", birth)
        if key not in self._cache:
            label = birth.name or f"{birth.birth_date:%d.%m.%Y} doğumlu kişi"
            self._cache[key] = Subject(label, _birth_person(birth), saved=False)
        return self._cache[key]
