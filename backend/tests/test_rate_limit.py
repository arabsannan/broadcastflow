"""F5: the public demo limits uploads and campaign starts per visitor."""

import pytest
from starlette.requests import Request

from app.api import dependencies
from app.core.config import settings
from app.core.errors import RateLimitedError
from app.core.rate_limit import SlidingWindowLimiter

CSV = b"Name,Number\nAma,+233241234567\n"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# --- the limiter -------------------------------------------------------------------


def test_allows_up_to_the_limit_then_refuses_with_a_retry_time():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=clock)
    limiter.hit("a")
    clock.now += 10
    limiter.hit("a")

    with pytest.raises(RateLimitedError) as exc_info:
        limiter.hit("a")

    assert exc_info.value.retry_after_seconds == 50  # when the first hit expires


def test_the_window_slides():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("a")
    clock.now += 60

    limiter.hit("a")  # the first hit has expired


def test_keys_are_limited_separately():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=FakeClock())
    limiter.hit("a")

    limiter.hit("b")


def test_idle_keys_are_forgotten():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=5, window_seconds=60, clock=clock)
    for key in ("a", "b", "c"):
        limiter.hit(key)
    clock.now += 61

    limiter.hit("d")

    assert list(limiter._hits) == ["d"]


# --- the API -----------------------------------------------------------------------


@pytest.fixture
def limits(monkeypatch):
    """Demo mode with tight, fresh limits: 2 uploads and 1 campaign start."""
    monkeypatch.setattr(settings, "app_mode", "demo")
    uploads = SlidingWindowLimiter(limit=2, window_seconds=600)
    campaigns = SlidingWindowLimiter(limit=1, window_seconds=600)
    monkeypatch.setattr(dependencies, "upload_limiter", uploads)
    monkeypatch.setattr(dependencies, "campaign_limiter", campaigns)


def _upload(client, visitor: str = "203.0.113.5"):
    return client.post(
        "/api/upload",
        files={"file": ("c.csv", CSV, "text/csv")},
        headers={"X-Forwarded-For": visitor},
    )


@pytest.mark.usefixtures("limits")
def test_demo_uploads_are_limited_per_visitor(client):
    assert _upload(client).status_code == 200
    assert _upload(client).status_code == 200

    refused = _upload(client)

    assert refused.status_code == 429
    assert refused.json()["code"] == "rate_limited"
    assert int(refused.headers["Retry-After"]) > 0
    assert _upload(client, visitor="198.51.100.7").status_code == 200  # someone else


@pytest.mark.usefixtures("limits")
def test_demo_campaign_starts_are_limited(client, dry_run_sender):
    dry_run_sender.connect()
    import_id = _upload(client).json()["import_id"]
    body = {"import_id": import_id, "template": "Hi {{name}}"}
    headers = {"X-Forwarded-For": "203.0.113.5"}

    assert client.post("/api/campaigns", json=body, headers=headers).status_code == 200
    refused = client.post("/api/campaigns", json=body, headers=headers)

    assert refused.status_code == 429


@pytest.mark.usefixtures("limits")
@pytest.mark.parametrize("action", ["resume", "retry"])
def test_resume_and_retry_count_as_campaign_starts(client, action):
    dependencies.campaign_limiter.hit("203.0.113.5")

    response = client.post(
        f"/api/campaigns/any/{action}", headers={"X-Forwarded-For": "203.0.113.5"}
    )

    assert response.status_code == 429


def test_the_local_app_has_no_limit(client, monkeypatch):
    monkeypatch.setattr(dependencies, "upload_limiter", SlidingWindowLimiter(1, 600))

    assert all(_upload(client).status_code == 200 for _ in range(3))


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("203.0.113.5", "203.0.113.5"),
        ("1.2.3.4, 203.0.113.5", "203.0.113.5"),  # a forged first entry is ignored
        (None, "testclient"),
    ],
)
def test_client_address_uses_the_proxys_entry(forwarded, expected):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    request = Request({"type": "http", "headers": headers, "client": ("testclient", 50000)})

    assert dependencies.client_address(request) == expected
