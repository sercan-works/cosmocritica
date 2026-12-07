import time
from unittest import mock

import pytest
from django import forms
from django.core import signing

from cosmocritica.core.antibot import (
    TIMESTAMP,
    AntiBotFormMixin,
    antibot_data,
    make_timestamp,
    read_timestamp,
)


class ContactForm(AntiBotFormMixin):
    name = forms.CharField()


def test_unbound_form_carries_a_fresh_timestamp():
    form = ContactForm()
    rendered = read_timestamp(form.fields[TIMESTAMP].initial)
    assert rendered is not None
    assert abs(rendered - time.time()) < 5


def test_human_submission_passes():
    form = ContactForm(data={"name": "Ayşe", **antibot_data(seconds_ago=5)})
    assert form.is_valid(), form.errors


def test_honeypot_rejects():
    form = ContactForm(data={"name": "Ayşe", **antibot_data(), "website": "http://spam.example"})
    assert not form.is_valid()
    assert form.bot_reason == "honeypot"


def test_too_fast_rejects():
    form = ContactForm(data={"name": "Ayşe", **antibot_data(seconds_ago=0.2)})
    assert not form.is_valid()
    assert form.bot_reason == "too_fast"


@pytest.mark.parametrize("value", ["", "garbage", signing.dumps(time.time(), salt="other-salt")])
def test_missing_or_forged_timestamp_rejects_then_allows_resubmit(value):
    form = ContactForm(data={"name": "Ayşe", "website": "", TIMESTAMP: value})
    assert not form.is_valid()
    assert form.bot_reason == "timestamp_invalid"
    # The re-rendered form carries a usable timestamp for the human's next attempt.
    retry = ContactForm(data=form.data)
    assert retry.is_valid(), retry.errors


def test_day_old_form_is_rejected():
    two_days_ago = time.time() - 2 * 86400
    with mock.patch("django.core.signing.time.time", return_value=two_days_ago):
        stale = make_timestamp(two_days_ago)
    form = ContactForm(data={"name": "Ayşe", "website": "", TIMESTAMP: stale})
    assert not form.is_valid()
    assert form.bot_reason == "timestamp_invalid"
