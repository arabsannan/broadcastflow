"""F5: security headers on every response."""

import pytest

from app.core.headers import SECURITY_HEADERS
from tests.helpers import make_client


@pytest.mark.parametrize(
    ("method", "path", "headers"),
    [
        ("get", "/api/health", {}),
        ("get", "/api/campaigns/missing", {}),  # an error response
        ("post", "/api/whatsapp/connect", {"X-BroadcastFlow-Client": ""}),  # rejected early
        ("get", "/api/config", {"Host": "evil.com"}),  # rejected by the Host check
    ],
)
def test_every_response_carries_the_security_headers(method, path, headers):
    response = getattr(make_client(), method)(path, headers=headers)

    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value


def test_the_policy_allows_only_this_site_and_google_fonts():
    policy = SECURITY_HEADERS["Content-Security-Policy"]

    assert "script-src 'self';" in policy
    assert "frame-ancestors 'none'" in policy
    assert "unsafe-inline" not in policy and "unsafe-eval" not in policy
    assert "https://fonts.googleapis.com" in policy and "https://fonts.gstatic.com" in policy
