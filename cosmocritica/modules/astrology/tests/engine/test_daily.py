"""Daily transits against the real ephemeris: windows, the Moon, sky events and day scores."""

import json
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.provider import wrap180
from cosmocritica.modules.astrology.engine import compute_natal
from cosmocritica.modules.astrology.engine import daily as D
from cosmocritica.modules.astrology.engine.data.aspects import TRANSIT_ASPECTS
from cosmocritica.modules.astrology.engine.transits import natal_points

BIRTH = datetime(1990, 3, 21, 5, 15, tzinfo=UTC)
ISTANBUL = (41.01384, 28.94966)
TZ = ZoneInfo("Europe/Istanbul")
ANGLE = {a.key: a.angle for a in TRANSIT_ASPECTS}


def boundaries(year: int, month: int, day: int, n: int) -> list[datetime]:
    first = datetime(year, month, day, tzinfo=TZ)
    return [first + timedelta(days=d) for d in range(n + 1)]


@pytest.fixture(scope="module")
def natal(provider):
    return compute_natal(provider, BIRTH, *ISTANBUL)


@pytest.fixture(scope="module")
def december(provider, natal):
    return D.daily_sky(provider, natal, boundaries(2026, 11, 30, 35))


def lon(provider, body: Body, moment: str) -> float:
    t = datetime.fromisoformat(moment)
    return float(provider.longitudes(provider.to_tt(t), [body])[body])


def events(sky: dict, kind: str, **match) -> list[dict]:
    return [e for e in sky["events"] if e["kind"] == kind and all(e.get(k) == v for k, v in match.items())]


def test_result_is_json_and_covers_every_day(december):
    json.dumps(december)
    assert december["n_days"] == 35 == len(december["days"])
    assert december["start"] == "2026-11-29T21:00+00:00"  # local midnight in Istanbul


def test_phases_fall_on_the_right_instants(provider, december):
    phases = events(december, "phase")
    assert [p["phase"] for p in phases] == [
        "last_quarter",
        "new_moon",
        "first_quarter",
        "full_moon",
        "last_quarter",
    ]
    full = events(december, "phase", phase="full_moon")[0]
    assert full["at"].startswith("2026-12-24T01:2")  # 24 December 2026, 01:28 UTC
    assert (full["sign"], full["day"]) == ("cancer", 24)
    for phase in phases:
        elongation = lon(provider, Body.MOON, phase["at"]) - lon(provider, Body.SUN, phase["at"])
        target = {"new_moon": 0, "first_quarter": 90, "full_moon": 180, "last_quarter": 270}[phase["phase"]]
        assert abs(float(wrap180(elongation - target))) < 0.05  # a minute of Moon motion is 0.008°
        assert phase["house"] is not None


def test_solstice_is_the_suns_ingress_into_capricorn(december):
    (ingress,) = events(december, "ingress", body="sun")
    assert (ingress["sign"], ingress["previous"], ingress["retrograde"]) == (
        "capricorn",
        "sagittarius",
        False,
    )
    assert ingress["at"].startswith("2026-12-21T20:5")  # December solstice 2026: 20:50 UTC


def test_the_moon_changes_sign_every_two_or_three_days(december):
    ingresses = events(december, "ingress", body="moon")
    assert 15 <= len(ingresses) <= 17
    gaps = [
        (datetime.fromisoformat(b["at"]) - datetime.fromisoformat(a["at"])).total_seconds() / 86400
        for a, b in pairwise(ingresses)
    ]
    assert all(1.8 < g < 3.0 for g in gaps)


def test_mercury_stations_of_autumn_2026(provider, natal):
    sky = D.daily_sky(provider, natal, boundaries(2026, 10, 1, 61))
    mercury = events(sky, "station", body="mercury")
    assert [(e["direction"], e["at"][:10]) for e in mercury] == [
        ("retro", "2026-10-24"),
        ("direct", "2026-11-13"),
    ]
    assert mercury[0]["sign"] == "scorpio"


def test_retrograde_ingress_is_flagged(provider, natal):
    # Venus, retrograde from 3 Oct 2026 at Scorpio 8°, backs into Libra on 25 October.
    sky = D.daily_sky(provider, natal, boundaries(2026, 10, 20, 10))
    (back,) = events(sky, "ingress", body="venus")
    assert (back["previous"], back["sign"], back["retrograde"]) == ("scorpio", "libra", True)
    assert back["at"].startswith("2026-10-25")


def test_transit_windows_are_exact_where_they_say(provider, natal, december):
    targets = {p.key: p.lon for p in natal_points(natal)}
    assert december["transits"]
    for transit in december["transits"]:
        body = Body(transit["body"])
        sides = (ANGLE[transit["aspect"]], -ANGLE[transit["aspect"]])
        for moment in transit["exact"]:
            distance = lon(provider, body, moment) - targets[transit["target"]]
            assert min(abs(float(wrap180(distance - s))) for s in sides) < 0.02
        if not transit["starts_before"]:
            distance = lon(provider, body, transit["start"]) - targets[transit["target"]]
            edge = min(abs(float(wrap180(distance - s))) for s in sides)
            assert edge == pytest.approx(transit["orb"], abs=0.03)


def test_day_orbs_stay_within_the_window(december):
    for transit in december["transits"]:
        days = [d for d, _orb in transit["days"]]
        assert days == sorted(days)
        assert all(0 <= d < december["n_days"] for d in days)
        assert all(0 <= orb <= transit["orb"] for _d, orb in transit["days"])
        exact_days = {
            (datetime.fromisoformat(x).astimezone(TZ).date() - datetime(2026, 11, 30).date()).days
            for x in transit["exact"]
        }
        for d, orb in transit["days"]:
            if d in exact_days:
                assert orb == 0.0


def test_the_moon_is_read_only_head_on(december):
    moon = [t for t in december["transits"] if t["body"] == "moon"]
    assert moon
    assert {t["target"] for t in moon} <= D.MOON_TARGETS
    assert {t["aspect"] for t in moon} <= D.MOON_ASPECTS
    fast = {t["body"] for t in december["transits"]}
    assert fast <= {str(b) for b in D.FAST_BODIES}


def test_days_hold_the_moon_and_the_sun(december):
    day = december["days"][24]
    assert day["moon"]["sign"] == "cancer"  # full moon day
    assert day["sun"]["sign"] == "capricorn"
    assert all(d["moon"]["house"] and d["sun"]["house"] for d in december["days"])
    houses = events(december, "house", body="moon")
    assert len(houses) >= 11  # the Moon passes every house in a month


def test_without_birth_time_there_are_no_houses_angles_or_natal_moon(provider):
    natal = compute_natal(provider, BIRTH, *ISTANBUL, time_known=False)
    sky = D.daily_sky(provider, natal, boundaries(2026, 12, 1, 31))
    assert not {t["target"] for t in sky["transits"]} & {"moon", "asc", "mc"}
    assert not events(sky, "house")
    assert all(d["moon"]["house"] is None for d in sky["days"])
    assert all("house" in p and p["house"] is None for p in events(sky, "phase"))


def test_needs_at_least_one_day(provider, natal):
    with pytest.raises(ValueError, match="at least one day"):
        D.daily_sky(provider, natal, boundaries(2026, 12, 1, 0))


# --- scores ------------------------------------------------------------------------------


def transit(body: str, target: str, aspect: str, orb: float = 2.0) -> dict:
    return {"body": body, "target": target, "aspect": aspect, "orb": orb, "days": [[0, 0.0]]}


def test_ease_follows_the_synastry_rules():
    assert D.ease(transit("venus", "sun", "trine")) == 1.0
    assert D.ease(transit("mars", "saturn", "square")) == 0.0
    assert D.ease(transit("venus", "saturn", "square")) == pytest.approx(0.2)  # Venus softens
    assert D.ease(transit("sun", "mars", "opposition")) == pytest.approx(0.25)
    assert D.ease(transit("mars", "pluto", "conjunction")) == pytest.approx(0.35)  # the harder planet
    assert D.ease(transit("venus", "mc", "conjunction")) == pytest.approx(D.MC_EASE)


def test_weight_falls_off_towards_the_orb_edge():
    t = transit("sun", "sun", "conjunction", orb=2.5)
    exact, edge = D.weight(t, 0.0), D.weight(t, 2.5)
    assert exact == pytest.approx(1.0 * 1.0 * 1.2)
    assert edge == pytest.approx(exact * 0.25)


@pytest.mark.parametrize(
    ("harmony", "tension", "band"),
    [(0.0, 0.0, "quiet"), (0.6, 0.6, "quiet"), (2.0, 0.2, "flow"), (0.2, 2.0, "tense"), (1.2, 1.0, "mixed")],
)
def test_band(harmony, tension, band):
    assert D.band(harmony, tension) == band


def test_day_scores_add_up_each_days_transits():
    scores = D.day_scores(
        [
            {**transit("venus", "sun", "trine"), "days": [[0, 0.0], [1, 1.0]]},
            {**transit("mars", "saturn", "square"), "days": [[1, 0.0]]},
        ],
        3,
    )
    assert scores[0]["tension"] == 0.0
    assert scores[0]["harmony"] > 0
    assert scores[1]["tension"] > 0
    assert scores[1]["harmony"] > 0
    assert scores[2] == {"harmony": 0.0, "tension": 0.0, "band": "quiet"}
    assert set(D.DAY_BANDS) == {"flow", "mixed", "tense", "quiet"}
