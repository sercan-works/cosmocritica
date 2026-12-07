"""Project-wide pytest fixtures."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache():
    """Rate limits and cached lookups must never leak between tests."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    """Django test client that looks like a real browser (an empty User-Agent counts as a bot)."""
    from django.test import Client

    from cosmocritica.core.testing import BROWSER_UA

    return Client(headers={"user-agent": BROWSER_UA})


@pytest.fixture
def fake_module():
    """Register a throwaway module with two chart kinds for platform tests."""
    from cosmocritica.core.registry import registry
    from cosmocritica.core.testing import FAKE_MODULE

    stored = registry.register(FAKE_MODULE)
    yield stored
    registry.unregister(FAKE_MODULE.slug)


@pytest.fixture
def cities(db):
    from cosmocritica.geo.models import City, Country
    from cosmocritica.geo.normalize import tr_fold

    tr = Country.objects.create(code="TR", name="Turkey", name_tr="Türkiye")

    def city(pk, name, lat, lon, population):
        return City.objects.create(
            geonameid=pk,
            name=name,
            display_name=f"{name}, Türkiye",
            search_key=tr_fold(name),
            country=tr,
            latitude=lat,
            longitude=lon,
            timezone="Europe/Istanbul",
            population=population,
        )

    return {
        "izmir": city(311046, "İzmir", "38.412720", "27.138380", 2_500_000),
        "istanbul": city(745044, "İstanbul", "41.013840", "28.949660", 15_000_000),
    }
