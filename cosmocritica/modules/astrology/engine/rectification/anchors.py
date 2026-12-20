"""Birth-story anchors: what someone remembers about the time, as evidence.

"The news came after the afternoon call to prayer" names a remembered *moment* (the
news arriving, not the birth), a *relation* (after), a *mark* of the day (the ikindi
call, computed for that date and place from the Sun) and who tells it. The birth came
before the news by a delay that depends on how the news travelled, so the anchor
favours births from a little before ikindi onwards rather than only after it.

Sun and prayer marks follow the Sun itself, so a wrong historical clock or summer-time
rule cannot move them; clock marks ("around three o'clock") go through the birthplace's
time zone the same way the birth time does.

A memory is weighed as fallible: right with a probability that depends on who tells
it (the birth then falls inside its windows), wrong otherwise (the birth may fall
anywhere that day). So a narrow, specific memory counts for more than a vague one.

Every number here (delay ranges, each teller's softness and error rate, day-part spans)
is a first estimate, to be tuned on calibration data.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import date, datetime, time, timedelta
from enum import StrEnum

import numpy as np

from cosmocritica.astro.provider import EphemerisProvider
from cosmocritica.astro.sun_events import Prayer, SunEvent, prayer_times, sun_events
from cosmocritica.astro.timeutil import NonexistentTimeError, resolve_local

from .evidence import Evidence, Window, soft_windows
from .grid import Grid


class Moment(StrEnum):
    """What the memory times."""

    BIRTH = "birth"
    NEWS = "news"  # the news of the birth arrived
    LABOR = "labor"  # labour pains began


class Relation(StrEnum):
    BEFORE = "before"
    AFTER = "after"
    AROUND = "around"
    BETWEEN = "between"  # ``mark`` … ``until``
    DURING = "during"  # a part of the day


class Mark(StrEnum):
    SABAH_EZANI = "sabah_ezani"
    FIRST_LIGHT = "first_light"  # hava aydınlanıyordu
    SUNRISE = "sunrise"
    OGLE_EZANI = "ogle_ezani"
    IKINDI_EZANI = "ikindi_ezani"
    SUNSET = "sunset"
    AKSAM_EZANI = "aksam_ezani"
    DARK = "dark"  # hava kararmıştı
    YATSI_EZANI = "yatsi_ezani"
    SAHUR = "sahur"
    IFTAR = "iftar"
    CLOCK = "clock"  # a wall-clock time, given in ``clock``


class DayPart(StrEnum):
    SABAHA_KARSI = "sabaha_karsi"
    SABAH = "sabah"
    OGLE = "ogle"
    IKINDI = "ikindi"
    AKSAM = "aksam"
    GECE = "gece"
    GECE_YARISI = "gece_yarisi"


class Teller(StrEnum):
    MOTHER = "mother"  # the mother herself
    WITNESS = "witness"  # someone who was there: father, grandmother, midwife
    FAMILY = "family"  # a family story, second hand
    UNSURE = "unsure"  # a vague memory


class Channel(StrEnum):
    """How the news of the birth travelled."""

    PRESENT = "present"  # told at once (waiting at the door)
    PHONE = "phone"
    MESSENGER = "messenger"  # someone came to tell
    UNKNOWN = "unknown"


#: Logistic edge softness (minutes) and the chance the memory is simply wrong, by teller.
TELLER_TRUST: dict[Teller, tuple[float, float]] = {
    Teller.MOTHER: (10.0, 0.08),
    Teller.WITNESS: (12.0, 0.10),
    Teller.FAMILY: (20.0, 0.20),
    Teller.UNSURE: (30.0, 0.40),
}
#: Minutes from the birth to the news arriving, by channel (equally likely within).
NEWS_DELAY: dict[Channel, tuple[float, float]] = {
    Channel.PRESENT: (0.0, 15.0),
    Channel.PHONE: (0.0, 45.0),
    Channel.MESSENGER: (15.0, 180.0),
    Channel.UNKNOWN: (0.0, 180.0),
}
#: How long labour lasted before the birth (minutes).
LABOR_DURATION: tuple[float, float] = (60.0, 1080.0)
OFFSET_STEP_MINUTES = 5.0
#: Half-width of "around" a mark: a call to prayer lasts a few minutes, memory adds more.
AROUND_MINUTES = 10.0
#: The morning call is not always read at imsak itself: a span after it.
SABAH_EZANI_SPAN_MINUTES = 40.0
#: Sahur is eaten in the hour and a half before imsak.
SAHUR_SPAN_MINUTES = 90.0

_ONE_MARK = (Relation.BEFORE, Relation.AFTER, Relation.AROUND)


class UnavailableMarkError(ValueError):
    """The Sun does not reach this mark on that day at that place (high latitude)."""


def _minutes(value: float) -> timedelta:
    return timedelta(minutes=value)


def local_instant(
    local_date: date, clock: time, tz_name: str, longitude: float, manual_offset_minutes: float | None
) -> datetime:
    """UTC instant of a wall-clock time; a time skipped by summer time reads as the clock showed it."""
    kwargs = {"fold": 0, "longitude": longitude, "manual_offset_minutes": manual_offset_minutes}
    try:
        return resolve_local(local_date, clock, tz_name, **kwargs).utc
    except NonexistentTimeError as exc:
        moved = exc.suggestion
        return resolve_local(moved.date(), moved.time(), tz_name, **kwargs).utc


@dataclass(frozen=True)
class DayClock:
    """The marks of one local date at the birthplace, as UTC instants."""

    date: date
    tz_name: str
    longitude: float
    start_utc: datetime  # the local midnight that starts the date
    end_utc: datetime  # the local midnight that ends it
    sun: Mapping[SunEvent, datetime | None]
    prayers: Mapping[Prayer, datetime | None]
    manual_offset_minutes: float | None = None

    def local(self, clock: time) -> datetime:
        return local_instant(self.date, clock, self.tz_name, self.longitude, self.manual_offset_minutes)

    def _need(self, value: datetime | None, name: str) -> datetime:
        if value is None:
            raise UnavailableMarkError(f"No {name} on {self.date.isoformat()} at this place.")
        return value

    def prayer(self, prayer: Prayer) -> datetime:
        return self._need(self.prayers[prayer], prayer.value)

    def event(self, event: SunEvent) -> datetime:
        return self._need(self.sun[event], event.value)

    def span(self, mark: Mark, clock: time | None = None) -> tuple[datetime, datetime]:
        """Earliest and latest instant a mark can mean (equal for a point in time)."""
        match mark:
            case Mark.SABAH_EZANI:
                imsak = self.prayer(Prayer.IMSAK)
                return imsak, imsak + _minutes(SABAH_EZANI_SPAN_MINUTES)
            case Mark.SAHUR:
                imsak = self.prayer(Prayer.IMSAK)
                return imsak - _minutes(SAHUR_SPAN_MINUTES), imsak
            case Mark.CLOCK:
                if clock is None:
                    raise ValueError("A clock mark needs a time.")
                point = self.local(clock)
            case Mark.FIRST_LIGHT:
                point = self.event(SunEvent.FIRST_LIGHT)
            case Mark.SUNRISE:
                point = self.event(SunEvent.SUNRISE)
            case Mark.SUNSET:
                point = self.event(SunEvent.SUNSET)
            case Mark.DARK:
                point = self.event(SunEvent.DARK)
            case Mark.OGLE_EZANI:
                point = self.prayer(Prayer.OGLE)
            case Mark.IKINDI_EZANI:
                point = self.prayer(Prayer.IKINDI)
            case Mark.AKSAM_EZANI | Mark.IFTAR:
                point = self.prayer(Prayer.AKSAM)
            case Mark.YATSI_EZANI:
                point = self.prayer(Prayer.YATSI)
            case _:  # pragma: no cover
                raise ValueError(f"Unknown mark: {mark}")
        return point, point

    def day_part(self, part: DayPart) -> list[Window]:
        imsak = self.prayer(Prayer.IMSAK)
        match part:
            case DayPart.SABAHA_KARSI:
                return [(imsak - _minutes(120), self.event(SunEvent.SUNRISE))]
            case DayPart.SABAH:
                return [(imsak, self.prayer(Prayer.OGLE) - _minutes(90))]
            case DayPart.OGLE:
                return [(self.prayer(Prayer.OGLE) - _minutes(90), self.prayer(Prayer.IKINDI))]
            case DayPart.IKINDI:
                return [(self.prayer(Prayer.IKINDI), self.prayer(Prayer.AKSAM))]
            case DayPart.AKSAM:
                yatsi = self.prayer(Prayer.YATSI)
                return [(self.prayer(Prayer.AKSAM) - _minutes(30), min(yatsi + _minutes(60), self.end_utc))]
            # Night windows stay open at midnight: no soft edge where the night goes on.
            case DayPart.GECE:
                return [(self.prayer(Prayer.YATSI), None), (None, imsak)]
            case DayPart.GECE_YARISI:
                return [(None, self.local(time(1))), (self.local(time(23)), None)]
        raise ValueError(f"Unknown day part: {part}")  # pragma: no cover


def day_clock(
    provider: EphemerisProvider,
    local_date: date,
    tz_name: str,
    latitude: float,
    longitude: float,
    *,
    manual_offset_minutes: float | None = None,
) -> DayClock:
    start = local_instant(local_date, time(0), tz_name, longitude, manual_offset_minutes)
    end = local_instant(local_date + timedelta(days=1), time(0), tz_name, longitude, manual_offset_minutes)
    sun = sun_events(provider, start, latitude, longitude)
    return DayClock(
        date=local_date,
        tz_name=tz_name,
        longitude=longitude,
        start_utc=start,
        end_utc=end,
        sun=sun,
        prayers=prayer_times(sun),
        manual_offset_minutes=manual_offset_minutes,
    )


def _clock_text(value: time | None) -> str | None:
    return None if value is None else value.strftime("%H:%M")


def _parse_clock(value: time | str | None) -> time | None:
    if value is None or isinstance(value, time):
        return value
    return time.fromisoformat(value)


@dataclass(frozen=True)
class Anchor:
    """One remembered fact about the time of day (storable via :meth:`to_dict`)."""

    key: str
    relation: Relation
    mark: Mark | None = None
    until: Mark | None = None  # BETWEEN only
    day_part: DayPart | None = None  # DURING only
    clock: time | None = None  # when ``mark`` is CLOCK
    until_clock: time | None = None  # when ``until`` is CLOCK
    moment: Moment = Moment.BIRTH
    channel: Channel = Channel.UNKNOWN  # NEWS only
    teller: Teller = Teller.FAMILY

    def __post_init__(self) -> None:
        for name, kind in (
            ("relation", Relation),
            ("mark", Mark),
            ("until", Mark),
            ("day_part", DayPart),
            ("moment", Moment),
            ("channel", Channel),
            ("teller", Teller),
        ):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, kind(value))
        object.__setattr__(self, "clock", _parse_clock(self.clock))
        object.__setattr__(self, "until_clock", _parse_clock(self.until_clock))
        if not self.key:
            raise ValueError("An anchor needs a key.")
        if self.relation == Relation.DURING:
            if self.day_part is None or self.mark is not None or self.until is not None:
                raise ValueError("'during' takes a day part and no marks.")
        elif self.relation == Relation.BETWEEN:
            if self.mark is None or self.until is None or self.day_part is not None:
                raise ValueError("'between' takes two marks.")
        elif self.mark is None or self.until is not None or self.day_part is not None:
            raise ValueError(f"'{self.relation}' takes exactly one mark.")
        if self.mark == Mark.CLOCK and self.clock is None:
            raise ValueError("A clock mark needs a time.")
        if self.until == Mark.CLOCK and self.until_clock is None:
            raise ValueError("A clock mark needs a time.")

    def to_dict(self) -> dict:
        out: dict = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, time):
                value = _clock_text(value)
            elif isinstance(value, StrEnum):
                value = value.value
            if value is not None:
                out[f.name] = value
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Anchor:
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown anchor fields: {sorted(unknown)}")
        return cls(**data)

    def windows(self, day: DayClock) -> list[Window]:
        """Where the remembered moment fell, as UTC windows on the birth date."""
        if self.relation == Relation.DURING:
            return day.day_part(self.day_part)
        first, last = day.span(self.mark, self.clock)
        match self.relation:
            case Relation.AFTER:
                return [(first, None)]
            case Relation.BEFORE:
                return [(None, last)]
            case Relation.AROUND:
                return [(first - _minutes(AROUND_MINUTES), last + _minutes(AROUND_MINUTES))]
        _, end = day.span(self.until, self.until_clock)
        if end > first:
            return [(first, end)]
        # "After yatsı, before the morning call": the night wraps round midnight, and
        # stays open there (no soft edge at 00:00 where the night goes on).
        return [(first, None), (None, end)]

    def offsets_minutes(self) -> np.ndarray:
        """Equally likely values of (remembered moment − birth)."""
        if self.moment == Moment.BIRTH:
            return np.zeros(1)
        lo, hi = NEWS_DELAY[self.channel] if self.moment == Moment.NEWS else LABOR_DURATION
        steps = np.arange(lo, hi + OFFSET_STEP_MINUTES / 2, OFFSET_STEP_MINUTES)
        return steps if self.moment == Moment.NEWS else -steps


def anchor_evidence(anchor: Anchor, grid: Grid, day: DayClock) -> Evidence:
    softness, error_rate = TELLER_TRUST[anchor.teller]
    windows = anchor.windows(day)
    meta = {
        "anchor": anchor.to_dict(),
        "windows": [[None if t is None else t.isoformat() for t in window] for window in windows],
    }
    return soft_windows(
        f"anchor:{anchor.key}",
        "anchor",
        grid,
        windows,
        offsets_minutes=anchor.offsets_minutes(),
        softness_minutes=softness,
        error_rate=error_rate,
        span=(day.start_utc, day.end_utc),
        meta=meta,
    )
