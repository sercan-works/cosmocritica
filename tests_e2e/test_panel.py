"""Accounts and the user panel in a real browser.

anonymous chart → sign up (verification mail sent) → the chart is in the panel →
edit the person → export → sign out (chart link is 404) → sign in → delete account.
"""

import json
import re

import pytest
from allauth.account.models import EmailAddress
from django.core import mail

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart, Person

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

EMAIL = "ayse@example.com"
PASSWORD = "Kozmik-Harita-2026!"


def pick_city(page, text: str = "izmir") -> None:
    page.fill("[data-city-input]", text)
    page.wait_for_selector("[data-city-results] li")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")


def create_anonymous_chart(page, base: str) -> str:
    page.goto(f"{base}/human-design/harita/yeni/")
    page.fill("#id_name", "Ayşe")
    page.fill("#id_birth_date", "1985-06-15")
    page.fill("#id_birth_time", "14:30")
    pick_city(page)
    page.wait_for_timeout(2100)  # anti-bot: humans take more than two seconds
    page.click("[data-submit]")
    page.wait_for_url(re.compile(r"/harita/[0-9a-f-]{36}/$"))
    return page.url


def sign_in(page, base: str) -> None:
    page.goto(f"{base}/hesap/login/")
    page.fill("input[name=login]", EMAIL)
    page.fill("input[name=password]", PASSWORD)
    page.click("form button[type=submit]")
    page.wait_for_url(f"{base}/panel/")


def test_member_journey(live_server, page, cities, console_errors):
    base = live_server.url
    chart_url = create_anonymous_chart(page, base)

    # Sign up: the page says the chart will move into the account.
    page.goto(f"{base}/hesap/signup/")
    assert "1 harita, giriş yaptığınızda" in page.locator(".auth-card").inner_text()
    page.fill("input[name=email]", EMAIL)
    page.fill("input[name=password1]", PASSWORD)
    page.fill("input[name=password2]", PASSWORD)
    page.click("form button[type=submit]")
    page.wait_for_url(f"{base}/panel/")
    assert [m.to for m in mail.outbox] == [[EMAIL]]  # address verification (optional) was sent
    assert page.locator(f'a[href="{chart_url.removeprefix(base)}"]').count() == 1
    assert Chart.objects.get().owner == User.objects.get(email=EMAIL)

    # Correct the birth time: the person and the chart are recomputed.
    page.click("text=Kişilerim")
    page.click("text=Düzenle")
    page.fill("#id_birth_time", "06:05")
    page.click("[data-submit]")
    page.wait_for_url(f"{base}/panel/kisiler/")
    assert "yeniden hesaplandı" in page.locator("[role=status]").inner_text()
    assert Person.objects.get().birth_time.strftime("%H:%M") == "06:05"

    # Export everything as JSON.
    page.click("text=Verilerim")
    with page.expect_download() as download:
        page.click("text=Verilerimi indir (JSON)")
    data = json.loads(download.value.path().read_text(encoding="utf-8"))
    assert [p["name"] for p in data["people"]] == ["Ayşe"]
    assert data["people"][0]["modules"]["humandesign"]["type"]

    # Sign out: the private chart is no longer reachable from this browser.
    page.click(".panel-nav button[type=submit]")
    page.wait_for_url(f"{base}/")
    response = page.goto(chart_url)
    assert response.status == 404
    assert len(console_errors) == 1
    assert "404" in console_errors[0]
    console_errors.clear()

    # Sign back in and delete the account.
    sign_in(page, base)
    page.click("text=Hesabı sil")
    page.fill("input[name=password]", PASSWORD)
    page.check("input[name=confirm]")
    page.click("text=Hesabımı kalıcı olarak sil")
    page.wait_for_url(f"{base}/")
    assert "silindi" in page.locator("[role=status]").inner_text()
    assert not User.objects.exists()
    assert not Person.objects.exists()
    assert ActivityLog.objects.filter(event=EventType.ACCOUNT_DELETED, user__isnull=True).exists()
    assert not ActivityLog.objects.filter(user__isnull=False).exists()

    assert console_errors == []


def test_account_pages_render_in_the_panel(live_server, page, console_errors):
    user = User.objects.create_user(EMAIL, PASSWORD)
    # allauth only lets a verified address add an authenticator app.
    EmailAddress.objects.create(user=user, email=EMAIL, verified=True, primary=True)
    base = live_server.url
    sign_in(page, base)
    for path in ("/hesap/email/", "/hesap/password/change/", "/hesap/2fa/", "/hesap/2fa/totp/activate/"):
        page.goto(f"{base}{path}")
        if "/reauthenticate/" in page.url:  # allauth asks for the password again before 2FA setup
            page.fill("input[name=password]", PASSWORD)
            page.click("form button[type=submit]")
            page.wait_for_url(f"{base}{path}")
        assert page.locator(".panel-nav").is_visible()
        assert page.locator("h1").count() == 1
    assert page.locator("img.auth-img--qr").is_visible()  # TOTP QR code (data: URI, allowed by the CSP)
    assert console_errors == []
