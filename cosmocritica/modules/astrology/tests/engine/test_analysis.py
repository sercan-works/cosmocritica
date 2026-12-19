from cosmocritica.modules.astrology.engine.analysis import analyze, balance, chart_ruler, stelliums
from cosmocritica.modules.astrology.engine.data.signs import PLANETS


def _bodies(placements: dict[str, tuple[str, int | None]]) -> dict[str, dict]:
    """Every planet in Aries/1st house unless overridden; plus the points, which never count."""
    bodies = {str(p): {"sign": "aries", "house": 1} for p in PLANETS}
    for key, (sign, house) in placements.items():
        bodies[key] = {"sign": sign, "house": house}
    bodies["chiron"] = {"sign": "cancer", "house": 4}
    bodies["north_node"] = {"sign": "cancer", "house": 4}
    return bodies


def test_balance_counts_the_ten_planets():
    bodies = _bodies({"moon": ("taurus", 2), "mercury": ("gemini", 3), "venus": ("cancer", 4)})
    result = balance(bodies)
    assert {k: len(v) for k, v in result["elements"].items()} == {"fire": 7, "earth": 1, "air": 1, "water": 1}
    assert result["modalities"]["fixed"] == ["moon"]
    assert sum(len(v) for v in result["modalities"].values()) == 10


def test_hemispheres_need_houses():
    bodies = _bodies({"sun": ("leo", 10), "moon": ("leo", 7), "mars": ("leo", 4)})
    hemi = balance(bodies)["hemispheres"]
    assert set(hemi["above"]) == {"sun", "moon"}
    assert "sun" in hemi["east"]
    assert "moon" in hemi["west"]
    assert "mars" in hemi["west"]
    assert "mars" in hemi["below"]
    no_time = {k: {**v, "house": None} for k, v in bodies.items()}
    assert balance(no_time)["hemispheres"] is None


def test_stelliums_by_sign_and_house():
    placements = {str(p): ("libra", 7) for p in PLANETS[3:]}  # Venus … Pluto
    placements |= {"sun": ("scorpio", 8), "moon": ("scorpio", 8), "mercury": ("virgo", 8)}
    result = stelliums(_bodies(placements))
    assert {"by": "sign", "key": "libra", "bodies": [str(p) for p in PLANETS[3:]]} in result
    assert {"by": "house", "key": 8, "bodies": ["sun", "moon", "mercury"]} in result
    assert not any(s["key"] == "scorpio" for s in result)  # only two planets


def test_chart_ruler():
    assert chart_ruler({"asc": {"sign": "scorpio"}}) == {"modern": "pluto", "traditional": "mars"}
    assert chart_ruler(None) is None


def test_analyze_shape():
    result = analyze(_bodies({}), None)
    assert set(result) == {"balance", "stelliums", "chart_ruler"}
