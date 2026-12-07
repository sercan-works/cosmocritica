import pytest
from django.test import RequestFactory, override_settings

from cosmocritica.core.ip import get_client_ip


@pytest.mark.parametrize(
    ("proxies", "xff", "expected"),
    [
        (0, "1.1.1.1", "10.0.0.1"),  # no proxy: header ignored entirely
        (1, "6.6.6.6, 2.2.2.2", "2.2.2.2"),  # spoofed left-most entry ignored
        (2, "6.6.6.6, 2.2.2.2, 3.3.3.3", "2.2.2.2"),
        (2, "3.3.3.3", "10.0.0.1"),  # fewer hops than proxies → fall back
    ],
)
def test_client_ip(proxies, xff, expected):
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=xff)
    with override_settings(TRUSTED_PROXY_COUNT=proxies):
        assert get_client_ip(request) == expected
