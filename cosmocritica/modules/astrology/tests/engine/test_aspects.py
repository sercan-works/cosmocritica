import pytest

from cosmocritica.modules.astrology.engine.aspects import Point, aspect_between, find_aspects


def test_exact_trine():
    hit = aspect_between(Point("mars", 10.0), Point("jupiter", 130.0))
    assert hit["aspect"] == "trine"
    assert hit["orb"] == pytest.approx(0.0)
    assert hit["major"] is True
    assert hit["out_of_sign"] is False


def test_wraps_around_aries():
    hit = aspect_between(Point("mars", 359.0), Point("venus", 1.5))
    assert hit["aspect"] == "conjunction"
    assert hit["orb"] == pytest.approx(2.5)
    assert hit["out_of_sign"] is True  # Pisces and Aries


@pytest.mark.parametrize(
    ("a", "b", "separation", "found"),
    [
        ("mars", "venus", 97.0, True),  # square, planet orb 7°
        ("mars", "venus", 97.5, False),
        ("sun", "mars", 98.5, True),  # a luminary widens it to 8.75°
        ("sun", "mars", 99.0, False),
        ("north_node", "chiron", 4.9, True),  # two points: a conjunction narrows to 5°
        ("north_node", "chiron", 5.5, False),
        ("north_node", "mars", 7.5, True),  # the wider of the two sets the orb
    ],
)
def test_orbs(a, b, separation, found):
    hit = aspect_between(Point(a, 100.0), Point(b, 100.0 + separation))
    assert (hit is not None) is found


def test_minor_aspects_have_tight_orbs():
    assert aspect_between(Point("mars", 0.0), Point("venus", 151.9))["aspect"] == "quincunx"
    assert aspect_between(Point("mars", 0.0), Point("venus", 46.9))["aspect"] == "semisquare"
    assert aspect_between(Point("mars", 0.0), Point("venus", 47.5)) is None
    assert aspect_between(Point("mars", 0.0), Point("venus", 72.5))["out_of_sign"] is None


def test_closest_aspect_wins_where_orbs_overlap():
    # 146.3° is within the luminary orbs of both the biquintile (144 ± 2.5) and the quincunx (150 ± 3.75).
    hit = aspect_between(Point("sun", 0.0), Point("moon", 146.3))
    assert hit["aspect"] == "biquintile"


@pytest.mark.parametrize(
    ("a", "b", "applying"),
    [
        (Point("moon", 10.0, 13.0), Point("mars", 15.0, 0.5), True),  # Moon catching up to a conjunction
        (Point("moon", 20.0, 13.0), Point("mars", 15.0, 0.5), False),  # past it
        (Point("sun", 0.0, 1.0), Point("moon", 177.0, 13.0), True),  # opposition closing from below
        (Point("sun", 0.0, 1.0), Point("mars", 177.0, -0.3), False),  # Mars backs away from it
        (Point("sun", 0.0, 1.0), Point("mars", 183.0, 0.5), True),  # 177° the other way round, closing
        (Point("sun", 0.0, 1.0), Point("mars", 183.0, 1.5), False),
        (Point("pluto", 299.4, 0.03), Point("asc", 60.5), True),  # angles are fixed
    ],
)
def test_applying(a, b, applying):
    assert aspect_between(a, b)["applying"] is applying


def test_find_aspects_within_one_chart_skips_asc_mc_and_sorts():
    points = [
        Point("sun", 0.0),
        Point("moon", 121.0),
        Point("mars", 46.0),
        Point("asc", 90.0),
        Point("mc", 0.5),
    ]
    hits = find_aspects(points)
    pairs = [(h["a"], h["b"]) for h in hits]
    assert ("asc", "mc") not in pairs
    assert [h["major"] for h in hits] == sorted((h["major"] for h in hits), reverse=True)
    majors = [h for h in hits if h["major"]]
    assert [h["orb"] for h in majors] == sorted(h["orb"] for h in majors)
    assert ("sun", "mc") in pairs
    assert ("sun", "mars") in pairs  # semisquare, minor


def test_find_aspects_between_two_charts_includes_same_planet():
    natal = [Point("sun", 10.0), Point("moon", 200.0)]
    transit = [Point("sun", 100.5, 1.0), Point("saturn", 11.0, 0.05)]
    hits = find_aspects(natal, transit)
    # Moon–Sun is 99.5° apart, outside the square's 8.75°; Moon–Saturn 171° is inside the opposition's 10°.
    assert {(h["a"], h["b"], h["aspect"]) for h in hits} == {
        ("sun", "sun", "square"),
        ("sun", "saturn", "conjunction"),
        ("moon", "saturn", "opposition"),
    }
