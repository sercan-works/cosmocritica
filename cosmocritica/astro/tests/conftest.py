from pathlib import Path

import pytest

from cosmocritica.astro.skyfield_provider import KERNEL_FILENAME, SkyfieldProvider

KERNEL = Path(__file__).resolve().parents[3] / "var" / "ephemeris" / KERNEL_FILENAME


@pytest.fixture(scope="session")
def provider() -> SkyfieldProvider:
    if not KERNEL.exists():
        pytest.skip("de440s.bsp missing — run `manage.py fetch_ephemeris`")
    return SkyfieldProvider(KERNEL)
