from datetime import UTC, date, datetime, time

import pytest

from cosmocritica.astro.timeutil import (
    TZDB_VERSION,
    AmbiguousTimeError,
    LocalTimeStatus,
    NonexistentTimeError,
    UnknownTimezoneError,
    resolve_local,
)


def test_normal_time_in_istanbul_after_2016_is_fixed_plus_three():
    res = resolve_local(date(2020, 7, 1), time(12, 0), "Europe/Istanbul")
    assert res.utc == datetime(2020, 7, 1, 9, 0, tzinfo=UTC)
    assert res.offset_minutes == 180
    assert res.status is LocalTimeStatus.NORMAL
    assert res.tzdb_version == TZDB_VERSION


def test_istanbul_2011_dst_gap_is_rejected_with_suggestion():
    # Turkey moved the 2011 DST start to Monday 28 March 03:00 → 04:00 (exam week).
    with pytest.raises(NonexistentTimeError) as exc:
        resolve_local(date(2011, 3, 28), time(3, 30), "Europe/Istanbul")
    assert exc.value.suggestion == datetime(2011, 3, 28, 4, 30)


def test_istanbul_2015_ambiguous_hour_requires_fold():
    # DST end was postponed to 8 November 2015 (elections): 04:00 → 03:00.
    with pytest.raises(AmbiguousTimeError) as exc:
        resolve_local(date(2015, 11, 8), time(3, 30), "Europe/Istanbul")
    first, second = exc.value.options
    assert (first.offset_minutes, second.offset_minutes) == (180, 120)
    assert first.is_dst
    assert not second.is_dst

    later = resolve_local(date(2015, 11, 8), time(3, 30), "Europe/Istanbul", fold=1)
    assert later.utc == datetime(2015, 11, 8, 1, 30, tzinfo=UTC)
    assert later.status is LocalTimeStatus.AMBIGUOUS_RESOLVED


def test_new_york_fall_back_hour_is_ambiguous():
    with pytest.raises(AmbiguousTimeError):
        resolve_local(date(2021, 11, 7), time(1, 30), "America/New_York")
    res = resolve_local(date(2021, 11, 7), time(1, 30), "America/New_York", fold=0)
    assert res.utc == datetime(2021, 11, 7, 5, 30, tzinfo=UTC)


def test_lmt_uses_birthplace_longitude():
    # Before standard time, a birth in Van (43.38°E) must use Van's local mean time,
    # not the LMT of the zone's reference city.
    lon = 43.38
    res = resolve_local(date(1870, 1, 1), time(12, 0), "Europe/Istanbul", longitude=lon)
    assert res.status is LocalTimeStatus.LMT
    assert res.offset_minutes == pytest.approx(lon * 4, abs=0.02)


def test_manual_offset_wins():
    res = resolve_local(date(1950, 5, 1), time(8, 0), "Europe/Istanbul", manual_offset_minutes=120)
    assert res.utc == datetime(1950, 5, 1, 6, 0, tzinfo=UTC)
    assert res.status is LocalTimeStatus.MANUAL_OFFSET


def test_unknown_zone():
    with pytest.raises(UnknownTimezoneError):
        resolve_local(date(2000, 1, 1), time(0, 0), "Mars/Olympus_Mons")
