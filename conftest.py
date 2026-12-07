"""Project-wide pytest fixtures."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache():
    """Rate limits and cached lookups must never leak between tests."""
    cache.clear()
    yield
    cache.clear()
