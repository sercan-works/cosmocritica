"""Resolve a civil birth date/time at a place into an exact UTC instant.

Rules (never silently guess):

* **Ambiguous** wall times (the repeated hour when DST ends) raise
  :class:`AmbiguousTimeError` carrying both candidate offsets unless the caller
  passes ``fold`` (0 = first occurrence, 1 = second).
* **Nonexistent** wall times (skipped when DST starts) raise
  :class:`NonexistentTimeError` with the corrected wall time as a suggestion.
* **Local Mean Time** periods (tzdb abbreviation ``LMT``, before a region adopted
  standard time) use the *birthplace* longitude (``lon / 15`` hours) instead of
  the zone's reference city, when the longitude is known.
* A manual UTC offset always wins and is recorded as such.

The bundled ``tzdata`` package is used instead of the OS database so every
machine resolves identically; its version is reported for auditability.
"""

from __future__ import annotations

import zoneinfo
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum

import tzdata

# Use the pinned tzdata package, never the host's /usr/share/zoneinfo.
zoneinfo.reset_tzpath(to=[])

TZDB_VERSION: str = tzdata.IANA_VERSION


class LocalTimeStatus(StrEnum):
    NORMAL = "normal"
    AMBIGUOUS_RESOLVED = "ambiguous_resolved"
    LMT = "lmt"
    MANUAL_OFFSET = "manual_offset"


@dataclass(frozen=True, slots=True)
class Resolution:
    utc: datetime
    offset_minutes: float
    status: LocalTimeStatus
    fold: int
    tz_name: str
    tzdb_version: str = TZDB_VERSION


@dataclass(frozen=True, slots=True)
class OffsetOption:
    fold: int
    offset_minutes: float
    is_dst: bool
    utc: datetime


class LocalTimeError(ValueError):
    pass


class AmbiguousTimeError(LocalTimeError):
    def __init__(self, options: tuple[OffsetOption, OffsetOption]):
        self.options = options
        super().__init__("Bu saat yaz saati geçişi nedeniyle iki kez yaşandı; hangisi olduğunu seçin.")


class NonexistentTimeError(LocalTimeError):
    def __init__(self, suggestion: datetime):
        self.suggestion = suggestion
        super().__init__(
            f"Bu saat yaz saati geçişi nedeniyle hiç yaşanmadı. Muhtemelen {suggestion:%H:%M} kastedildi."
        )


class UnknownTimezoneError(LocalTimeError):
    pass


def get_zone(tz_name: str) -> zoneinfo.ZoneInfo:
    try:
        return zoneinfo.ZoneInfo(tz_name)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError) as exc:
        raise UnknownTimezoneError(f"Bilinmeyen saat dilimi: {tz_name}") from exc


def _minutes(td: timedelta | None) -> float:
    assert td is not None
    return td.total_seconds() / 60.0


def resolve_local(
    local_date: date,
    local_time: time,
    tz_name: str,
    *,
    fold: int | None = None,
    longitude: float | None = None,
    manual_offset_minutes: float | None = None,
) -> Resolution:
    naive = datetime.combine(local_date, local_time.replace(tzinfo=None))

    if manual_offset_minutes is not None:
        utc = (naive - timedelta(minutes=manual_offset_minutes)).replace(tzinfo=UTC)
        return Resolution(utc, float(manual_offset_minutes), LocalTimeStatus.MANUAL_OFFSET, 0, tz_name)

    zone = get_zone(tz_name)
    first = naive.replace(tzinfo=zone, fold=0)
    second = naive.replace(tzinfo=zone, fold=1)

    if first.utcoffset() != second.utcoffset():
        round_trip_first = first.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
        round_trip_second = second.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
        if round_trip_first != naive and round_trip_second != naive:
            # Spring-forward gap: interpret with the pre-transition offset and show
            # the wall time that instant actually had.
            raise NonexistentTimeError(suggestion=round_trip_first)
        if fold is None:
            raise AmbiguousTimeError(
                (
                    OffsetOption(0, _minutes(first.utcoffset()), bool(first.dst()), first.astimezone(UTC)),
                    OffsetOption(1, _minutes(second.utcoffset()), bool(second.dst()), second.astimezone(UTC)),
                )
            )
        chosen = second if fold else first
        return Resolution(
            chosen.astimezone(UTC),
            _minutes(chosen.utcoffset()),
            LocalTimeStatus.AMBIGUOUS_RESOLVED,
            int(bool(fold)),
            tz_name,
        )

    if first.tzname() == "LMT" and longitude is not None:
        offset = timedelta(seconds=round(longitude / 15.0 * 3600.0))
        utc = (naive - offset).replace(tzinfo=UTC)
        return Resolution(utc, _minutes(offset), LocalTimeStatus.LMT, 0, tz_name)

    status = LocalTimeStatus.LMT if first.tzname() == "LMT" else LocalTimeStatus.NORMAL
    return Resolution(first.astimezone(UTC), _minutes(first.utcoffset()), status, 0, tz_name)
