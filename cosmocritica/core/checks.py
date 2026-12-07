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
