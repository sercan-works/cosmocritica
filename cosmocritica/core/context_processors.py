"""Template context shared by every page."""

from django.conf import settings


def site(request):
    return {"SITE_NAME": settings.COSMO_SITE_NAME}
