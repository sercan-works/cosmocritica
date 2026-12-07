"""Django-side access to the process-wide ephemeris provider."""

from functools import cache
from pathlib import Path

from django.conf import settings

from cosmocritica.astro.provider import EphemerisProvider
from cosmocritica.astro.skyfield_provider import KERNEL_FILENAME, SkyfieldProvider

#: SHA-256 of NASA JPL's de440s.bsp (32,726,016 bytes). Verified on download.
DE440S_SHA256 = "c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2"
DE440S_URLS = (
    "https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de440s.bsp",
    "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp",
)


def kernel_path() -> Path:
    return Path(settings.COSMO_EPHEMERIS_DIR) / KERNEL_FILENAME


@cache
def get_provider() -> EphemerisProvider:
    return SkyfieldProvider(kernel_path())
