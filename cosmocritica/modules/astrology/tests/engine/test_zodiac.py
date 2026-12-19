import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.modules.astrology.engine.data import signs as S
from cosmocritica.modules.astrology.engine.zodiac import dignities_of, rulers_of, sign_of, zodiac_position


@pytest.mark.parametrize(
    ("lon", "sign", "degree"),
    [
        (0.0, "aries", 0.0),
        (29.999, "aries", 29.999),
        (30.0, "taurus", 0.0),
        (280.5, "capricorn", 10.5),
        (359.99, "pisces", 29.99),
        (360.0, "aries", 0.0),
        (-0.5, "pisces", 29.5),
    ],
)
def test_zodiac_position(lon, sign, degree):
    position = zodiac_position(lon)
    assert position["sign"] == sign
    assert position["degree"] == pytest.approx(degree)
    assert 0.0 <= position["lon"] < 360.0


def test_elements_and_modalities_cycle():
    assert [S.ELEMENT[s] for s in ("aries", "taurus", "gemini", "cancer", "leo")] == [
        "fire",
        "earth",
        "air",
        "water",
        "fire",
    ]
    assert [S.MODALITY[s] for s in ("aries", "taurus", "gemini", "cancer")] == [
        "cardinal",
        "fixed",
        "mutable",
        "cardinal",
    ]
    assert sign_of(15.0) == "aries"


@pytest.mark.parametrize(
    ("body", "sign", "expected"),
    [
        (Body.SUN, "leo", ["domicile"]),
        (Body.SUN, "aquarius", ["detriment"]),
        (Body.SUN, "aries", ["exaltation"]),
        (Body.SUN, "libra", ["fall"]),
        (Body.SUN, "gemini", []),
        (Body.MERCURY, "virgo", ["domicile", "exaltation"]),
        (Body.MERCURY, "pisces", ["detriment", "fall"]),
        (Body.MARS, "scorpio", ["domicile"]),  # classical planets keep traditional domiciles
        (Body.MARS, "taurus", ["detriment"]),
        (Body.SATURN, "aquarius", ["domicile"]),
        (Body.PLUTO, "scorpio", ["domicile"]),
        (Body.PLUTO, "taurus", ["detriment"]),
        (Body.URANUS, "leo", ["detriment"]),
        (Body.NEPTUNE, "virgo", ["detriment"]),
        (Body.PLUTO, "aries", []),  # no exaltation for the outer planets
        (Body.CHIRON, "virgo", []),
        (Body.NORTH_NODE, "gemini", []),
        (Body.LILITH, "scorpio", []),
    ],
)
def test_dignities(body, sign, expected):
    assert dignities_of(body, sign) == expected


def test_rulers():
    assert rulers_of("scorpio") == {"modern": "pluto", "traditional": "mars"}
    assert rulers_of("aquarius") == {"modern": "uranus", "traditional": "saturn"}
    assert rulers_of("pisces") == {"modern": "neptune", "traditional": "jupiter"}
    assert rulers_of("gemini") == {"modern": "mercury", "traditional": "mercury"}


def test_every_sign_has_exactly_one_domicile_ruler_per_scheme():
    for scheme in (S.TRADITIONAL_RULER, S.MODERN_RULER):
        assert set(scheme) == set(S.SIGNS)
