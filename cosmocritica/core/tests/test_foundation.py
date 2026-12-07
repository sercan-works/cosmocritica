import pytest
from django.conf import settings


@pytest.mark.django_db
def test_health_endpoint_reports_ok(client):
    response = client.get("/saglik/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_public_pages_enforce_csp_with_nonce(client):
    response = client.get("/")
    assert response.status_code == 200
    policy = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy
    assert "unsafe-inline" not in policy
    assert "unsafe-eval" not in policy
    assert "frame-ancestors 'none'" in policy


@pytest.mark.django_db
def test_admin_csp_is_report_only(client):
    from cosmocritica.accounts.models import User

    client.force_login(User.objects.create_superuser("sahip@example.com", "x" * 12))
    response = client.get("/" + settings.ADMIN_URL_PREFIX)
    assert response.status_code == 200
    assert "Content-Security-Policy" not in response.headers
    assert "Content-Security-Policy-Report-Only" in response.headers


@pytest.mark.django_db
def test_turkish_is_served_even_for_english_browsers(client):
    response = client.get("/", HTTP_ACCEPT_LANGUAGE="en")
    assert response.status_code == 200
    assert b'lang="tr"' in response.content
