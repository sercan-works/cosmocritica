import json
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from cosmocritica.astro.sun_events import Prayer
from cosmocritica.modules.astrology.engine.rectification import (
    Anchor,
    Channel,
    DayPart,
    Mark,
    Moment,
    Relation,
    Teller,
    UnavailableMarkError,
    anchor_evidence,
    build_grid,
    day_clock,
    soft_windows,
)

from .conftest import GRID_START

ISTANBUL = (41.0082, 28.9784)
TZ = "Europe/Istanbul"
LOCAL = ZoneInfo(TZ)


def build(provider, day: date, tz: str = TZ, place=ISTANBUL):
    clock = day_clock(provider, day, tz, *place)
    grid = build_grid(provider, clock.start_utc, clock.end_utc - timedelta(minutes=1), *place)
    return clock, grid


@pytest.fixture(scope="module")
def winter(provider):
    return build(provider, date(2026, 12, 20))


def weight(evidence, grid, when: datetime) -> float:
    """Relative weight (best slice = 1) of the slice nearest ``when``."""
    index = int(np.argmin([abs((t - when).total_seconds()) for t in grid.times_utc]))
    return float(np.exp(evidence.contribution()[index]))


def local(day: date, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(day, time(hh, mm), LOCAL)


def test_day_clock_follows_the_published_times(winter):
    clock, _ = winter
    assert clock.start_utc == datetime(2026, 12, 19, 21, tzinfo=UTC)
    assert clock.end_utc == datetime(2026, 12, 20, 21, tzinfo=UTC)
    ikindi = clock.prayers[Prayer.IKINDI]
    assert abs((ikindi - local(clock.date, 15, 25)).total_seconds()) < 120  # Diyanet: 15:25


def test_born_after_ikindi(winter):
    clock, grid = winter
    anchor = Anchor("a", Relation.AFTER, mark=Mark.IKINDI_EZANI, teller=Teller.MOTHER)
    ev = anchor_evidence(anchor, grid, clock)
    ikindi = clock.prayers[Prayer.IKINDI]
    assert weight(ev, grid, ikindi + timedelta(hours=2)) == pytest.approx(1.0, abs=0.01)
    assert weight(ev, grid, ikindi) == pytest.approx(0.5, abs=0.06)
    # A mother's memory is wrong 8 % of the time; when right, the birth is in the
    # share of the day after ikindi. Before ikindi only the "wrong" branch is left.
    share = (clock.end_utc - ikindi) / (clock.end_utc - clock.start_utc)
    expected = 0.08 / (0.92 / share + 0.08)
    assert weight(ev, grid, ikindi - timedelta(hours=2)) == pytest.approx(expected, rel=0.02)


def test_a_narrow_memory_counts_for_more_than_a_wide_one(winter):
    clock, grid = winter
    narrow = Anchor("n", Relation.AROUND, mark=Mark.CLOCK, clock=time(16), teller=Teller.MOTHER)
    wide = Anchor("w", Relation.DURING, day_part=DayPart.OGLE, teller=Teller.MOTHER)
    contrast = []
    for anchor in (narrow, wide):
        ev = anchor_evidence(anchor, grid, clock)
        contrast.append(float(np.ptp(ev.loglik)))
    assert contrast[0] > contrast[1] + 1.0


def test_a_less_reliable_teller_moves_less(winter):
    clock, grid = winter
    spread = {}
    for teller in (Teller.MOTHER, Teller.UNSURE):
        anchor = Anchor("t", Relation.AFTER, mark=Mark.IKINDI_EZANI, teller=teller)
        spread[teller] = float(np.ptp(anchor_evidence(anchor, grid, clock).loglik))
    assert spread[Teller.MOTHER] > spread[Teller.UNSURE] + 1.0


def test_news_after_ikindi_reaches_back_before_it(winter):
    """'The news came after ikindi' by messenger: the birth may be up to three hours earlier."""
    clock, grid = winter
    anchor = Anchor(
        "news",
        Relation.AFTER,
        mark=Mark.IKINDI_EZANI,
        moment=Moment.NEWS,
        channel=Channel.MESSENGER,
        teller=Teller.MOTHER,
    )
    ev = anchor_evidence(anchor, grid, clock)
    ikindi = clock.prayers[Prayer.IKINDI]
    assert weight(ev, grid, ikindi - timedelta(minutes=10)) > 0.9
    assert 0.4 < weight(ev, grid, ikindi - timedelta(minutes=90)) < 0.7
    assert weight(ev, grid, ikindi - timedelta(hours=4)) < 0.1


def test_labour_began_at_the_morning_call(winter):
    clock, grid = winter
    anchor = Anchor(
        "labor", Relation.AROUND, mark=Mark.SABAH_EZANI, moment=Moment.LABOR, teller=Teller.WITNESS
    )
    ev = anchor_evidence(anchor, grid, clock)
    imsak = clock.prayers[Prayer.IMSAK]
    assert weight(ev, grid, imsak + timedelta(hours=6)) > 0.9
    assert weight(ev, grid, imsak - timedelta(hours=1)) < 0.15


def test_night_between_yatsi_and_the_morning_call_wraps_midnight(winter):
    clock, grid = winter
    anchor = Anchor(
        "night", Relation.BETWEEN, mark=Mark.YATSI_EZANI, until=Mark.SABAH_EZANI, teller=Teller.MOTHER
    )
    assert len(anchor.windows(clock)) == 2
    ev = anchor_evidence(anchor, grid, clock)
    assert weight(ev, grid, local(clock.date, 2)) > 0.95
    assert weight(ev, grid, local(clock.date, 23, 30)) > 0.95
    assert weight(ev, grid, local(clock.date, 12)) < 0.1


@pytest.mark.parametrize(
    ("part", "inside", "outside"),
    [
        (DayPart.GECE_YARISI, [(0, 30), (23, 30)], [(12, 0)]),
        (DayPart.IKINDI, [(16, 30)], [(10, 0), (20, 0)]),
        (DayPart.SABAH, [(8, 30)], [(14, 0), (2, 0)]),
    ],
)
def test_day_parts(winter, part, inside, outside):
    clock, grid = winter
    ev = anchor_evidence(Anchor("p", Relation.DURING, day_part=part, teller=Teller.MOTHER), grid, clock)
    for hh, mm in inside:
        assert weight(ev, grid, local(clock.date, hh, mm)) > 0.9
    for hh, mm in outside:
        assert weight(ev, grid, local(clock.date, hh, mm)) < 0.15


def test_clock_marks_use_the_historical_zone(provider):
    clock, grid = build(provider, date(1995, 6, 15))  # Turkish summer time then: UTC+3
    assert clock.local(time(15)) == datetime(1995, 6, 15, 12, tzinfo=UTC)
    anchor = Anchor("c", Relation.AROUND, mark=Mark.CLOCK, clock=time(15), teller=Teller.MOTHER)
    ev = anchor_evidence(anchor, grid, clock)
    peak = grid.times_utc[int(np.argmax(ev.loglik))]
    assert abs((peak - datetime(1995, 6, 15, 12, tzinfo=UTC)).total_seconds()) <= 4 * 60


def test_sun_marks_do_not_move_with_a_wrong_clock(provider):
    day = date(1995, 6, 15)
    summer = day_clock(provider, day, TZ, *ISTANBUL, manual_offset_minutes=180)
    winter_time = day_clock(provider, day, TZ, *ISTANBUL, manual_offset_minutes=120)
    gap = summer.prayers[Prayer.IKINDI] - winter_time.prayers[Prayer.IKINDI]
    assert abs(gap.total_seconds()) < 1


def test_a_wall_time_skipped_by_summer_time_still_resolves(provider):
    clock = day_clock(provider, date(2024, 3, 31), "Europe/Berlin", 52.52, 13.40)
    assert clock.local(time(2, 30)) == datetime(2024, 3, 31, 1, 30, tzinfo=UTC)


def test_marks_the_sun_never_reaches(provider):
    hamburg = (53.55, 9.99)
    clock, grid = build(provider, date(2026, 6, 21), "Europe/Berlin", hamburg)
    with pytest.raises(UnavailableMarkError):
        anchor_evidence(Anchor("x", Relation.AFTER, mark=Mark.SABAH_EZANI), grid, clock)
    anchor_evidence(Anchor("y", Relation.AFTER, mark=Mark.SUNRISE), grid, clock)


def test_evidence_key_and_meta(winter):
    clock, grid = winter
    ev = anchor_evidence(Anchor("x", Relation.BEFORE, mark=Mark.AKSAM_EZANI), grid, clock)
    assert ev.key == "anchor:x"
    assert ev.kind == "anchor"
    json.dumps(ev.meta)
    assert ev.meta["anchor"] == {
        "key": "x",
        "relation": "before",
        "mark": "aksam_ezani",
        "moment": "birth",
        "channel": "unknown",
        "teller": "family",
    }
    assert ev.meta["windows"][0][0] is None


def test_anchor_round_trip():
    anchor = Anchor(
        "k",
        "between",
        mark="clock",
        clock="14:30",
        until="aksam_ezani",
        moment="news",
        channel="phone",
        teller="witness",
    )
    assert anchor.clock == time(14, 30)
    assert anchor.relation is Relation.BETWEEN
    data = anchor.to_dict()
    assert data["clock"] == "14:30"
    assert Anchor.from_dict(data) == anchor


@pytest.mark.parametrize(
    "kwargs",
    [
        {"relation": "during"},
        {"relation": "during", "day_part": "gece", "mark": "sunrise"},
        {"relation": "between", "mark": "sunrise"},
        {"relation": "after"},
        {"relation": "after", "mark": "sunrise", "until": "sunset"},
        {"relation": "after", "mark": "clock"},
        {"relation": "between", "mark": "sunrise", "until": "clock"},
    ],
)
def test_anchor_rejects_incomplete_shapes(kwargs):
    with pytest.raises(ValueError, match=r"takes|needs"):
        Anchor("k", **kwargs)


def test_anchor_rejects_unknown_values():
    with pytest.raises(ValueError, match="not a valid"):
        Anchor("k", "after", mark="noon-ish")
    with pytest.raises(ValueError, match="Unknown anchor fields"):
        Anchor.from_dict({"key": "k", "relation": "after", "mark": "sunrise", "mood": "calm"})
    with pytest.raises(ValueError, match="key"):
        Anchor("", "after", mark="sunrise")


# --- the windows primitive on a synthetic grid ------------------------------------


def at(minutes: float) -> datetime:
    return GRID_START + timedelta(minutes=minutes)


def relative(evidence) -> np.ndarray:
    return np.exp(evidence.contribution())


def test_an_offset_shifts_the_window(make_grid):
    grid = make_grid()
    news = soft_windows("x", "anchor", grid, [(at(600), at(700))], offsets_minutes=[60], softness_minutes=1)
    w = relative(news)
    assert w[int(588 / 4)] > 0.99  # born 09:48 → news 10:48, inside
    assert w[int(692 / 4)] < 0.3  # born 11:32 → news 12:32, outside


def test_offsets_average_into_a_ramp(make_grid):
    grid = make_grid()
    ev = soft_windows(
        "x",
        "anchor",
        grid,
        [(at(600), None)],
        offsets_minutes=np.arange(0, 121, 5),
        softness_minutes=1,
        max_ratio=1e3,
    )
    w = relative(ev)
    assert w[int(600 / 4)] == pytest.approx(1.0, abs=0.03)
    assert w[int(540 / 4)] == pytest.approx(0.5, abs=0.03)
    assert w[int(460 / 4)] < 0.01


def test_windows_primitive_rejects_bad_input(make_grid):
    grid = make_grid()
    with pytest.raises(ValueError, match="at least one window"):
        soft_windows("x", "anchor", grid, [])
    with pytest.raises(ValueError, match="offsets_minutes"):
        soft_windows("x", "anchor", grid, [(at(0), None)], offsets_minutes=[])
    with pytest.raises(ValueError, match="offsets_minutes"):
        soft_windows("x", "anchor", grid, [(at(0), None)], offsets_minutes=[np.nan])
    with pytest.raises(ValueError, match="error_rate"):
        soft_windows("x", "anchor", grid, [(at(0), None)], error_rate=1.0)
    far = at(100_000)
    with pytest.raises(ValueError, match="outside the span"):
        soft_windows(
            "x", "anchor", grid, [(far, far + timedelta(minutes=5))], error_rate=0.1, softness_minutes=1
        )


def test_fallible_window_is_a_mixture_over_the_span(make_grid):
    grid = make_grid()  # 360 slices over 1436 minutes
    ev = soft_windows(
        "x", "anchor", grid, [(at(0), at(359))], error_rate=0.1, softness_minutes=0.5, span=(at(0), at(1436))
    )
    w = relative(ev)
    share = 359 / 1436
    assert w[int(100 / 4)] == pytest.approx(1.0)
    assert w[int(1000 / 4)] == pytest.approx(0.1 / (0.9 / share + 0.1), rel=0.02)
    assert ev.max_ratio == float("inf")
