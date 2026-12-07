"""robots.txt and the public part of sitemap.xml."""

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_robots_txt_hides_private_pages_and_links_the_sitemap(client):
    response = client.get("/robots.txt")
    body = response.content.decode()
    assert response["Content-Type"] == "text/plain; charset=utf-8"
    for path in ("/panel/", "/harita/", "/hesap/", "/api/", reverse("humandesign:kb-search")):
        assert f"Disallow: {path}\n" in body
    assert f"Allow: {reverse('charts:new')}\n" in body
    assert "Sitemap: http://testserver/sitemap.xml" in body
    assert "yonetim" not in body  # the admin path is not advertised


def test_sitemap_lists_landing_pages(client):
    response = client.get("/sitemap.xml")
    xml = response.content.decode()
    assert response.status_code == 200
    for name in ("core:home", "charts:new", "humandesign:index", "humandesign:personal-create"):
        assert f"{reverse(name)}</loc>" in xml


def test_sitemap_skips_disabled_modules(client):
    from cosmocritica.core.models import ModuleSetting

    ModuleSetting.objects.update_or_create(slug="humandesign", defaults={"enabled": False})
    xml = client.get("/sitemap.xml").content.decode()
    assert reverse("humandesign:index") not in xml
    assert "bilgi-bankasi" not in xml
