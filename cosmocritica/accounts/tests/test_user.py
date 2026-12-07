import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError


@pytest.mark.django_db
def test_email_is_normalised_and_case_insensitive_unique():
    User = get_user_model()
    user = User.objects.create_user("Ayse@Example.COM", "a-strong-pass-123")
    assert user.email == "ayse@example.com"
    assert User.objects.get_by_natural_key("AYSE@example.com") == user
    with pytest.raises(IntegrityError):
        User.objects.create_user("ayse@example.com", "another-pass-123")


@pytest.mark.django_db
def test_superuser_flags():
    admin = get_user_model().objects.create_superuser("owner@example.com", "a-strong-pass-123")
    assert admin.is_staff
    assert admin.is_superuser
