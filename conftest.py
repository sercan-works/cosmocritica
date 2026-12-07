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
