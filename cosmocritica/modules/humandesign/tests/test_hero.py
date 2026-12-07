"""Home-page hero and the cached transit API."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pytest
from django.urls import reverse

from cosmocritica.activity.models import ActivityLog
from cosmocritica.core.antibot import antibot_data
from cosmocritica.core.models import ModuleSetting
from cosmocritica.modules.humandesign import transit as transit_mod
from cosmocritica.modules.humandesign.transit import bucket_start, current_transit

pytestmark = pytest.mark.django_db
API = "/api/v1/hd/transit/"


def test_bucket_start_floors_to_five_minutes():
    assert bucket_start(datetime(2026, 12, 7, 16, 34, 59, tzinfo=UTC)) == datetime(
        2026, 12, 7, 16, 30, tzinfo=UTC
    )
    assert bucket_start(datetime(2026, 12, 7, 16, 35, tzinfo=UTC)) == datetime(
        2026, 12, 7, 16, 35, tzinfo=UTC
    )


def test_transit_is_computed_once_per_bucket(monkeypatch):
    calls = []
    real = transit_mod.compute_transit
    monkeypatch.setattr(transit_mod, "compute_transit", lambda *a: calls.append(a) or real(*a))
    first = current_transit(datetime(2026, 12, 7, 16, 31, tzinfo=UTC))
    again = current_transit(datetime(2026, 12, 7, 16, 34, tzinfo=UTC))
    later = current_transit(datetime(2026, 12, 7, 16, 36, tzinfo=UTC))
    assert len(calls) == 2
    assert first == again
    assert later["at_utc"] == "2026-12-07T16:35:00+00:00"
    assert len(first["activations"]) == 13
    assert all(set(tokens) == {"t"} for tokens in first["bodygraph"]["gates"].values())


def test_transit_api_is_cacheable_with_etag(client):
    response = client.get(API)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"at_utc", "valid_until", "bodygraph", "activations", "refresh_seconds"}
    max_age = int(re.search(r"max-age=(\d+)", response["Cache-Control"])[1])
    assert response["Cache-Control"].startswith("public")
    assert 30 <= max_age <= 300
    assert response["ETag"]
    assert client.get(API, headers={"if-none-match": response["ETag"]}).status_code == 304
    assert not ActivityLog.objects.exists()  # API calls are not page views


def test_home_renders_the_hero_with_server_side_transit(client):
    html = client.get("/").content.decode()
    assert "data-hero" in html
    assert f'action="{reverse("humandesign:personal-create")}"' in html
    assert 'name="_variant" value="hero"' in html
    blob = re.search(r'<script id="hero-transit" type="application/json">(.*?)</script>', html, re.S)[1]
    state = json.loads(blob)["bodygraph"]
    # The SVG is already drawn in the transit state: no API call is needed on first paint.
    assert len(state["gates"]) >= 8
    assert html.count('class="bg-gate c1-t is-active"') == len(state["gates"])
    assert html.count("data-body-index=") == 13


def test_owner_can_switch_the_hero_off_by_disabling_the_module(client):
    ModuleSetting.objects.update_or_create(slug="humandesign", defaults={"enabled": False})
    html = client.get("/").content.decode()
    assert "data-hero" not in html


def test_hero_validation_errors_return_the_compact_form(client):
    data = {"_variant": "hero", "name": "", "birth_date": "", "time_accuracy": "exact", **antibot_data()}
    response = client.post(
        reverse("humandesign:personal-create"), data, headers={"accept": "application/json"}
    )
    assert response.status_code == 422
    form_html = response.json()["html"]["form"]
    assert form_html.lstrip().startswith("<form")
    assert "data-hero-form" in form_html
    assert "errorlist" in form_html
