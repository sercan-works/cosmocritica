"""System checks for platform-level prerequisites."""

from django.core.checks import Error, Tags, Warning, register

from .ephemeris import kernel_path

_HINT = "Run `python manage.py fetch_ephemeris`."


@register(Tags.compatibility)
def ephemeris_present(app_configs, **kwargs):
    if kernel_path().exists():
        return []
    return [Warning(f"Ephemeris kernel missing at {kernel_path()}.", hint=_HINT, id="astro.W001")]


@register(Tags.compatibility, deploy=True)
def ephemeris_present_for_deploy(app_configs, **kwargs):
    if kernel_path().exists():
        return []
    return [Error("Ephemeris kernel missing; chart calculation will fail.", hint=_HINT, id="astro.E001")]


@register(Tags.security, deploy=True)
def site_domain_for_deploy(app_configs, **kwargs):
    from django.conf import settings

    domain = getattr(settings, "COSMO_SITE_DOMAIN", "")
    if domain and not domain.startswith(("localhost", "127.0.0.1")):
        return []
    return [
        Warning(
            f"COSMO_SITE_DOMAIN is {domain!r}; e-mail links would point there.",
            hint="Set COSMO_SITE_DOMAIN to the public host name and run migrate.",
            id="core.W001",
        )
    ]


@register(Tags.security, deploy=True)
def staff_mfa_for_deploy(app_configs, **kwargs):
    from django.conf import settings

    if getattr(settings, "COSMO_REQUIRE_STAFF_MFA", False):
        return []
    return [
        Warning(
            "COSMO_REQUIRE_STAFF_MFA is off: staff can open the admin (all birth data) with a password only.",
            id="core.W002",
        )
    ]
