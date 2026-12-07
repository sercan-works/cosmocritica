import pytest
from django.core.management import call_command

from cosmocritica.theming.models import SiteTheme
from cosmocritica.theming.tokens import PRESETS

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def css_var(page, name: str) -> str:
    return page.evaluate(f"getComputedStyle(document.documentElement).getPropertyValue('--cc-{name}').trim()")


def test_switching_theme_in_admin_recolours_site_and_bodygraph(live_server, page, settings, console_errors):
    settings.DEBUG = True  # /dev/bodygraph/ is a debug page
    call_command("seed_themes", verbosity=0)

    page.goto(f"{live_server.url}/dev/bodygraph/")
    assert css_var(page, "bg") == PRESETS["kozmik-altin"]["tokens"]["bg"]
    sacral = page.locator('[data-center="sacral"]')
    assert sacral.evaluate("el => getComputedStyle(el).fill") == "rgb(224, 86, 91)"  # #e0565b

    paper = SiteTheme.objects.get(slug="mistik-kagit")
    paper.is_active = True
    paper.save()
    page.reload()
    assert css_var(page, "bg") == PRESETS["mistik-kagit"]["tokens"]["bg"]
    assert sacral.evaluate("el => getComputedStyle(el).fill") == "rgb(200, 85, 61)"  # #c8553d
    assert "fx-paper" in page.evaluate("document.body.className")
    assert console_errors == []


def test_apply_state_switches_without_reload(live_server, page, settings, console_errors):
    settings.DEBUG = True
    page.goto(f"{live_server.url}/dev/bodygraph/")
    page.evaluate("window.__marker = 42")
    page.uncheck("#animate")
    page.click('[data-state-key="composite"]')
    assert page.locator(".bg-gate.c1-m1").count() > 0
    assert page.locator(".bg-gate.c1-m2, .bg-gate.c2-m2").count() > 0
    page.click('[data-state-key="empty"]')
    assert page.locator(".bg-gate.is-active").count() == 0
    assert page.locator(".bg-center.is-defined").count() == 0
    page.check("#animate")
    page.click('[data-state-key="personal"]')
    page.wait_for_timeout(1500)
    assert page.locator(".bg-channel.is-defined").count() > 0
    assert page.evaluate("window.__marker") == 42  # no reload happened
    assert console_errors == []
