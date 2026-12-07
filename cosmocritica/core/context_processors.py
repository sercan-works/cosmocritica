"""Template context shared by every page."""

from django.conf import settings
from django.utils.functional import SimpleLazyObject


def site(request):
    from .modules import nav_modules

    return {
        "SITE_NAME": settings.COSMO_SITE_NAME,
        # Lazy: pages that never render the navigation pay nothing.
        "nav_modules": SimpleLazyObject(nav_modules),
    }
