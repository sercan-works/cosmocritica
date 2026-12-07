import json
import uuid

import pytest
from django.http import Http404
from django.test import override_settings

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.charts.services import begin_chart
from cosmocritica.core.models import ModuleSetting
from cosmocritica.core.policy import Decision, PolicyDenied, check, denied_response
from cosmocritica.core.testing import BOT_UA, make_request

pytestmark = pytest.mark.django_db

TWO_PER_HOUR = {"chart.create": ("2/h",)}


@override_settings(COSMO_RATE_LIMITS=TWO_PER_HOUR)
def test_rate_limit_denies_with_429_and_logs_once(fake_module):
    vid = uuid.uuid4()
    for _ in range(2):
        begin_chart(make_request(visitor_id=vid), "testmod", "single")
    for _ in range(2):
        with pytest.raises(PolicyDenied) as exc:
            begin_chart(make_request(visitor_id=vid), "testmod", "single")
    decision = exc.value.decision
    assert decision.status == 429
    assert decision.code == "rate_limited"
    assert 0 < decision.retry_after <= 3600
    logs = ActivityLog.objects.filter(event=EventType.RATE_LIMITED)
    assert logs.count() == 1  # not once per rejected request
    log = logs.get()
    assert log.object_key == "chart.create"
    assert log.visitor_id == vid
    assert log.metadata["module"] == "testmod"


@override_settings(COSMO_RATE_LIMITS=TWO_PER_HOUR)
def test_rate_limit_also_applies_per_ip_across_new_cookies(fake_module):
    for _ in range(2):
        begin_chart(make_request(visitor_id=uuid.uuid4()), "testmod", "single")
    with pytest.raises(PolicyDenied):
        begin_chart(make_request(visitor_id=uuid.uuid4()), "testmod", "single")


@override_settings(COSMO_RATE_LIMITS=TWO_PER_HOUR)
def test_staff_is_exempt_from_rate_limits(fake_module):
    staff = User.objects.create_user("owner@example.com", "x" * 12, is_staff=True)
    for _ in range(4):
        begin_chart(make_request(user=staff, visitor_id=uuid.uuid4()), "testmod", "single")


def test_blocked_visitor_is_denied_403_and_logged(fake_module):
    vid = uuid.uuid4()
    Visitor.objects.create(id=vid, is_blocked=True)
    with pytest.raises(PolicyDenied) as exc:
        begin_chart(make_request(visitor_id=vid), "testmod", "single")
    assert exc.value.decision.status == 403
    assert exc.value.decision.code == "blocked"
    assert ActivityLog.objects.filter(event=EventType.POLICY_DENIED, visitor_id=vid).exists()


def test_anonymous_bot_cannot_create(fake_module):
    with pytest.raises(PolicyDenied) as exc:
        begin_chart(make_request(ua=BOT_UA), "testmod", "single")
    assert exc.value.decision.code == "bot"


def test_unknown_or_disabled_kind_is_404(fake_module):
    with pytest.raises(Http404):
        begin_chart(make_request(), "testmod", "nope")
    with pytest.raises(Http404):
        begin_chart(make_request(), "nomodule", "single")
    ModuleSetting.objects.update_or_create(slug="testmod", defaults={"enabled": False})
    with pytest.raises(Http404):
        begin_chart(make_request(), "testmod", "single")


def test_allowed_action_returns_allow():
    assert check(make_request(), "something.without.limits").allowed


def test_denied_response_json_and_html():
    decision = Decision(False, "rate_limited", "Yavaş", 429, retry_after=125)
    json_resp = denied_response(make_request(HTTP_ACCEPT="application/json"), decision)
    assert json_resp.status_code == 429
    assert json_resp["Retry-After"] == "125"
    body = json.loads(json_resp.content)
    assert body == {
        "ok": False,
        "code": "rate_limited",
        "message": "Yavaş",
        "retry_after": 125,
        "require_challenge": False,
    }
    html_resp = denied_response(make_request(), decision)
    assert html_resp.status_code == 429
    content = html_resp.content.decode()
    assert "Yavaş" in content
    assert "3 dakika" in content
