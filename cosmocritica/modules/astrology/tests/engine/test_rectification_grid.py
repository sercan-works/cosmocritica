from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from cosmocritica.modules.astrology.engine import compute_natal, scan_window
from cosmocritica.modules.astrology.engine.rectification import Grid, build_grid, infer, sign_names

ISTANBUL = (41.0082, 28.9784)
NOON = datetime(2024, 1, 1, 9, 45, tzinfo=UTC)  # local noon in Istanbul (UTC+3)
DAY = (NOON - timedelta(hours=12), NOON + timedelta(hours=12) - timedelta(minutes=1))


@pytest.fixture(scope="module")
def day_grid(provider):
    return build_grid(provider, *DAY, *ISTANBUL)


def test_whole_day_grid_has_one_slice_per_degree_of_ascendant(day_grid):
    assert day_grid.n == 360
    assert day_grid.start_utc == DAY[0]
    assert day_grid.end_utc == DAY[1]
    assert day_grid.step_minutes == pytest.approx(4.0, abs=0.01)
    assert set(day_grid.asc_sign.tolist()) == set(sign_names(np.arange(0, 360, 30)).tolist())
    assert not day_grid.fell_back


@pytest.mark.parametrize("index", [0, 97, 180, 311, 359])
def test_slices_match_a_full_natal_chart(provider, day_grid, index):
    natal = compute_natal(provider, day_grid.times_utc[index], *ISTANBUL)
    assert day_grid.asc[index] == pytest.approx(natal["angles"]["asc"]["lon"], abs=1e-3)
    assert day_grid.mc[index] == pytest.approx(natal["angles"]["mc"]["lon"], abs=1e-3)
    assert day_grid.asc_sign[index] == natal["angles"]["asc"]["sign"]
    for body in ("sun", "moon", "saturn"):
        assert day_grid.house(body)[index] == natal["bodies"][body]["house"]
        assert day_grid.sign(body)[index] == natal["bodies"][body]["sign"]


def test_uniform_prior_gives_each_sign_its_rising_time(provider, day_grid):
    """With no evidence, sign shares equal the share of the day each sign rises."""
    scan = scan_window(provider, *DAY, *ISTANBUL)
    expected = {item["value"]: item["share"] for item in scan["attributes"]["asc_sign"]}
    shares = infer(day_grid, floor=0).sign_shares()
    assert shares.keys() == expected.keys()
    for sign, share in shares.items():
        assert share == pytest.approx(expected[sign], abs=0.002)
    # Istanbul's latitude: Virgo rises for more than twice as long as Aries.
    assert shares["virgo"] > 2 * shares["aries"]


def test_sun_house_follows_the_clock(day_grid):
    """Sun at the top of the chart around noon, in the 12th just after sunrise."""
    noon = int(np.argmin([abs((t - NOON).total_seconds()) for t in day_grid.times_utc]))
    assert day_grid.house("sun")[noon] in (9, 10)
    after_sunrise = datetime(2024, 1, 1, 6, 0, tzinfo=UTC)  # 09:00 local; sunrise ≈ 08:28
    index = int(np.argmin([abs((t - after_sunrise).total_seconds()) for t in day_grid.times_utc]))
    assert day_grid.house("sun")[index] == 12


def test_build_grid_rejects_bad_windows():
    with pytest.raises(ValueError, match="timezone-aware"):
        build_grid(None, datetime(2024, 1, 1), datetime(2024, 1, 2), *ISTANBUL)
    with pytest.raises(ValueError, match="end after"):
        build_grid(None, NOON, NOON, *ISTANBUL)


def test_grid_validates_its_arrays():
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    times = (t0, t0 + timedelta(minutes=4))
    with pytest.raises(ValueError, match="at least two"):
        Grid(times_utc=times[:1], asc=np.zeros(1), mc=np.zeros(1))
    with pytest.raises(ValueError, match="timezone-aware"):
        Grid(times_utc=(datetime(2024, 1, 1), datetime(2024, 1, 2)), asc=np.zeros(2), mc=np.zeros(2))
    with pytest.raises(ValueError, match="increasing"):
        Grid(times_utc=(times[1], times[0]), asc=np.zeros(2), mc=np.zeros(2))
    with pytest.raises(ValueError, match="one value per slice"):
        Grid(times_utc=times, asc=np.zeros(3), mc=np.zeros(2))
