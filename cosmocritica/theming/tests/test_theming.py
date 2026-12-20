import re

import pytest
from django.core.management import call_command
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.theming.admin import field_name
from cosmocritica.theming.contrast import contrast_issues, contrast_ratio
from cosmocritica.theming.models import SiteTheme
from cosmocritica.theming.services import active_theme
from cosmocritica.theming.tokens import (
    DEFAULT_PRESET,
    FONTS,
    PRESETS,
    TOKEN_KEYS,
    TOKENS,
    TokenError,
    normalize_color,
    preset_css,
    validate_tokens,
)

# --- tokens (pure) -----------------------------------------------------------------


@pytest.mark.parametrize("slug", sorted(PRESETS))
def test_presets_define_every_token_and_pass_contrast(slug):
    preset = PRESETS[slug]
    assert set(preset["tokens"]) == TOKEN_KEYS
    assert validate_tokens(preset["tokens"]) == preset["tokens"]
    assert preset["font_display"] in FONTS
    assert preset["font_body"] in FONTS
    assert contrast_issues(preset["tokens"]) == []


def test_contrast_ratio_reference_values():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast_ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("bad", ["red", "#12345", "#1234567", "url(x)", "#abc;}body{", ""])
def test_only_hex_colours_are_accepted(bad):
    with pytest.raises(TokenError):
        normalize_color(bad)


def test_short_hex_is_expanded():
    assert normalize_color("#ABC") == "#aabbcc"


def test_unknown_token_rejected():
    with pytest.raises(TokenError, match="Bilinmeyen"):
        validate_tokens({"bg": "#000000", "evil": "#000000"})


def test_preset_css_declares_all_tokens():
    css = preset_css(DEFAULT_PRESET)
    for key in TOKEN_KEYS:
        assert f"--cc-{key}:" in css
    assert "--cc-font-display:" in css
    assert "--cc-display-tracking:" in css
    assert f"color-scheme:{PRESETS[DEFAULT_PRESET]['color_scheme']};" in css


# --- model, CSS view, active theme --------------------------------------------------


@pytest.fixture
def themes(db):
    call_command("seed_themes", verbosity=0)
    return {t.slug: t for t in SiteTheme.objects.all()}


@pytest.mark.django_db
def test_without_themes_site_falls_back_to_default_preset(client):
    assert active_theme().slug == DEFAULT_PRESET
    response = client.get("/")
    url = f"/tema/{DEFAULT_PRESET}.0.css"
    assert url in response.content.decode()
    css = client.get(url)
    assert css.status_code == 200
    assert css["Content-Type"].startswith("text/css")


def test_seed_is_idempotent_and_activates_default(themes):
    call_command("seed_themes", verbosity=0)
    assert SiteTheme.objects.count() == len(PRESETS)
    assert SiteTheme.objects.get(is_active=True).slug == DEFAULT_PRESET
    assert all(t.is_preset for t in SiteTheme.objects.all())


def test_activating_a_theme_switches_the_site(client, themes):
    paper = themes["mistik-kagit"]
    paper.is_active = True
    paper.save()
    assert SiteTheme.objects.filter(is_active=True).count() == 1
    html = client.get("/").content.decode()
    assert f"/tema/mistik-kagit.{paper.version}.css" in html
    assert "fx-paper" in html
    assert 'class="scheme-light"' in html


def test_saving_bumps_version_and_old_url_redirects(client, themes):
    theme = themes["mor-nebula"]
    old = theme.version
    theme.tokens = {**theme.tokens, "primary": "#ff00aa"}
    theme.save()
    assert theme.version == old + 1
    css = client.get(theme.css_url())
    assert css.status_code == 200
    assert "--cc-primary:#ff00aa;" in css.content.decode()
    assert "immutable" in css["Cache-Control"]
    stale = client.get(f"/tema/mor-nebula.{old}.css")
    assert stale.status_code == 302
    assert stale["Location"] == theme.css_url()
    assert client.get(theme.css_url(), headers={"if-none-match": css["ETag"]}).status_code == 304


def test_unknown_theme_css_404(client, db):
    assert client.get("/tema/yok.1.css").status_code == 404


def test_new_tokens_fall_back_to_base_preset(themes):
    theme = themes["kozmik-altin"]
    theme.tokens = {"bg": "#000000"}
    theme.save()
    resolved = theme.resolved_tokens()
    assert resolved["bg"] == "#000000"
    assert resolved["primary"] == PRESETS["kozmik-altin"]["tokens"]["primary"]


def test_theme_css_is_not_a_page_view(client, themes):
    from cosmocritica.activity.models import ActivityLog

    client.get(themes["kozmik-altin"].css_url())
    assert not ActivityLog.objects.exists()


# --- admin -------------------------------------------------------------------------


@pytest.fixture
def admin_client(client, db):
    user = User.objects.create_superuser("sahip@example.com", "x" * 12)
    client.force_login(user)
    return client


def test_admin_change_form_has_a_picker_per_token_and_preview(admin_client, themes):
    theme = themes["kozmik-altin"]
    html = admin_client.get(reverse("admin:theming_sitetheme_change", args=[theme.pk])).content.decode()
    assert len(re.findall(r'type="color"', html)) == len(TOKENS)
    assert 'id="cc-theme-preview"' in html
    assert 'id="cc-font-stacks"' in html


def test_admin_save_warns_on_low_contrast(admin_client, themes):
    theme = themes["kozmik-altin"]
    data = {
        "name": theme.name, "slug": theme.slug, "is_active": "on", "base_preset": theme.base_preset,
        "color_scheme": "dark", "font_display": "cinzel", "font_body": "inter", "radius": "14",
        "background_effect": "stars", "glow_strength": "0.7",
    }  # fmt: skip
    for token in TOKENS:
        data[field_name(token.key)] = theme.resolved_tokens()[token.key]
    data[field_name("text")] = data[field_name("bg")]  # invisible text
    response = admin_client.post(
        reverse("admin:theming_sitetheme_change", args=[theme.pk]), data, follow=True
    )
    assert response.status_code == 200
    theme.refresh_from_db()
    assert theme.tokens["text"] == theme.tokens["bg"]
    assert "Düşük kontrast" in response.content.decode()


def test_admin_activate_and_duplicate_actions(admin_client, themes):
    paper = themes["mistik-kagit"]
    admin_client.post(reverse("admin:theming_sitetheme_activate_detail", args=[paper.pk]))
    assert SiteTheme.objects.get(is_active=True) == paper
    admin_client.post(reverse("admin:theming_sitetheme_duplicate_detail", args=[paper.pk]))
    copy = SiteTheme.objects.get(slug="mistik-kagit-kopya")
    assert not copy.is_preset
    assert not copy.is_active
    assert copy.tokens == paper.tokens


def test_presets_and_active_theme_cannot_be_deleted(admin_client, themes):
    url = reverse("admin:theming_sitetheme_delete", args=[themes["mor-nebula"].pk])
    assert admin_client.post(url, {"post": "yes"}).status_code == 403
    assert SiteTheme.objects.filter(slug="mor-nebula").exists()


def test_preview_is_staff_only_and_frameable_by_self(client, admin_client, themes):
    from django.test import Client

    from cosmocritica.core.testing import BROWSER_UA

    url = reverse("theming:preview", args=["mor-nebula"])
    anon = Client(headers={"user-agent": BROWSER_UA})
    assert anon.get(url).status_code == 302  # to admin login
    response = admin_client.get(url)
    assert response.status_code == 200
    assert response["X-Frame-Options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in response["Content-Security-Policy"]
    assert "/tema/mor-nebula." in response.content.decode()
    assert "data-bodygraph" in response.content.decode()
