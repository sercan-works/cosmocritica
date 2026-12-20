from datetime import UTC, date, datetime, time, timedelta, timezone
from itertools import pairwise

import pytest

from cosmocritica.astro.sun_events import Prayer, SunEvent, asr_altitude, prayer_times, sun_events

TURKEY = timezone(timedelta(hours=3))
ISTANBUL = (41.0082, 28.9784)
ANKARA = (39.9334, 32.8597)

#: Diyanet İşleri Başkanlığı, namazvakitleri.diyanet.gov.tr (2026 yearly tables, read 2026-12-20):
#: İmsak, Güneş, Öğle, İkindi, Akşam, Yatsı.
DIYANET = {
    ISTANBUL: {
        date(2026, 1, 1): "06:50 08:22 13:12 15:32 17:53 19:19",
        date(2026, 3, 1): "06:08 07:32 13:22 16:28 19:01 20:20",
        date(2026, 6, 1): "03:32 05:27 13:07 17:06 20:36 22:23",
        date(2026, 9, 1): "04:53 06:23 13:09 16:49 19:45 21:09",
        date(2026, 12, 1): "06:31 08:02 12:58 15:22 17:44 19:09",
        date(2026, 12, 20): "06:45 08:18 13:06 15:25 17:45 19:12",
    },
    ANKARA: {
        date(2026, 1, 1): "06:33 08:03 12:57 15:20 17:41 19:05",
        date(2026, 3, 1): "05:53 07:15 13:06 16:14 18:47 20:04",
        date(2026, 6, 1): "03:24 05:15 12:51 16:48 20:18 22:01",
        date(2026, 9, 1): "04:41 06:09 12:54 16:34 19:28 20:51",
        date(2026, 12, 1): "06:15 07:44 12:42 15:10 17:31 18:55",
        date(2026, 12, 20): "06:28 07:59 12:51 15:12 17:33 18:58",
    },
}
#: The same pages' "Astronomik Güneş Doğuş / Batış" for 20 December 2026.
ASTRONOMICAL = {ISTANBUL: ("08:25", "17:38"), ANKARA: ("08:06", "17:26")}

CASES = [(place, day, row) for place, rows in DIYANET.items() for day, row in rows.items()]


def local_midnight(day: date) -> datetime:
    return datetime.combine(day, time(0), TURKEY).astimezone(UTC)


def at(day: date, hhmm: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(hhmm), TURKEY)


@pytest.mark.parametrize(("place", "day", "row"), CASES)
def test_prayer_times_match_diyanet(provider, place, day, row):
    """Within two minutes: Diyanet rounds to the minute and uses its own city points."""
    times = prayer_times(sun_events(provider, local_midnight(day), *place))
    for prayer, published in zip(Prayer, row.split(), strict=True):
        gap = (times[prayer] - at(day, published)).total_seconds() / 60
        assert abs(gap) < 2.0, f"{prayer}: {gap:+.1f} min"


@pytest.mark.parametrize("place", [ISTANBUL, ANKARA])
def test_astronomical_sunrise_and_sunset(provider, place):
    day = date(2026, 12, 20)
    events = sun_events(provider, local_midnight(day), *place)
    rise, fall = ASTRONOMICAL[place]
    assert abs((events[SunEvent.SUNRISE] - at(day, rise)).total_seconds()) < 90
    assert abs((events[SunEvent.SUNSET] - at(day, fall)).total_seconds()) < 90


def test_events_come_in_order(provider):
    events = sun_events(provider, local_midnight(date(2026, 6, 1)), *ISTANBUL)
    order = [events[e] for e in SunEvent]
    assert all(a < b for a, b in pairwise(order))


def test_no_true_night_near_the_solstice_up_north(provider):
    """Hamburg in June: the Sun never gets 18° (or 17°) below the horizon."""
    hamburg = (53.55, 9.99)
    start = datetime(2026, 6, 20, 22, tzinfo=UTC)  # local midnight (UTC+2)
    events = sun_events(provider, start, *hamburg)
    assert events[SunEvent.IMSAK] is None
    assert events[SunEvent.YATSI] is None
    assert events[SunEvent.SUNRISE] is not None
    assert prayer_times(events)[Prayer.IMSAK] is None


def test_polar_night(provider):
    tromso = (69.65, 18.96)
    events = sun_events(provider, datetime(2026, 12, 20, 23, tzinfo=UTC), *tromso)
    assert events[SunEvent.SUNRISE] is None
    assert events[SunEvent.SUNSET] is None
    assert events[SunEvent.NOON] is not None


def test_asr_altitude():
    assert asr_altitude(30.0, 30.0) == pytest.approx(45.0)  # Sun overhead at noon: shadow = object
    assert asr_altitude(41.0, -23.4) < asr_altitude(41.0, 23.4)  # winter asr comes at a lower Sun


def test_naive_start_is_rejected(provider):
    with pytest.raises(ValueError, match="timezone-aware"):
        sun_events(provider, datetime(2026, 1, 1), *ISTANBUL)
