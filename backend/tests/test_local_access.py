"""A6: loopback-only access, Host allow-list, and the CSRF client header."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import (
    CLIENT_HEADER,
    host_without_port,
    is_allowed_host,
    is_connection_allowed,
    is_loopback,
)
from tests.helpers import make_client

FRONTEND = "http://localhost:5173"


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", True),
        ("127.5.6.7", True),
        ("::1", True),
        ("localhost", True),
        ("0.0.0.0", False),
        ("192.168.1.20", False),
        ("10.0.0.1", False),
        ("evil.com", False),
        ("", False),
        (None, False),
    ],
)
def test_is_loopback(host, expected):
    assert is_loopback(host) is expected


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("localhost", "localhost"),
        ("localhost:8000", "localhost"),
        ("127.0.0.1:5173", "127.0.0.1"),
        ("[::1]:8000", "::1"),
        ("[::1]", "::1"),
    ],
)
def test_host_without_port(header, expected):
    assert host_without_port(header) == expected


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("localhost:8000", True),
        ("LOCALHOST", True),
        ("127.0.0.1", True),
        ("[::1]:8000", True),
        ("evil.com", False),
        ("localhost.evil.com", False),
        ("", False),
        (None, False),
    ],
)
def test_is_allowed_host(header, expected):
    assert is_allowed_host(header, ["localhost", "127.0.0.1", "::1"]) is expected


@pytest.mark.parametrize(
    ("server", "allow_remote", "expected"),
    [
        (("127.0.0.1", 8000), False, True),
        (("::1", 8000), False, True),
        (("192.168.1.20", 8000), False, False),
        (("0.0.0.0", 8000), False, False),
        (("192.168.1.20", 8000), True, True),
        (None, False, True),  # Unix socket: local only
    ],
)
def test_is_connection_allowed(server, allow_remote, expected):
    assert is_connection_allowed(server, allow_remote) is expected


# --- API behaviour -----------------------------------------------------------


def test_post_without_client_header_is_refused_and_does_nothing(client, dry_run_sender):
    response = client.post("/api/whatsapp/connect", headers={CLIENT_HEADER: ""})

    assert response.status_code == 403
    assert response.json()["code"] == "missing_client_header"
    assert not dry_run_sender.status().connected


def test_upload_without_client_header_is_refused():
    bare = make_client(headers={})
    response = bare.post(
        "/api/upload", files={"file": ("c.csv", b"Name,Number\nA,+233241234567\n")}
    )

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Requests must come from the BroadcastFlow app.",
        "code": "missing_client_header",
    }


def test_reads_do_not_need_the_client_header():
    assert make_client(headers={}).get("/api/health").status_code == 200


def test_post_with_client_header_is_allowed(client, dry_run_sender):
    response = client.post("/api/whatsapp/connect")

    assert response.status_code == 202
    assert dry_run_sender.status().connected


@pytest.mark.parametrize(("method", "path"), [("get", "/api/config"), ("post", "/api/health")])
def test_unknown_host_is_refused(client, method, path):
    response = getattr(client, method)(path, headers={"Host": "evil.com"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid Host header.", "code": "invalid_host"}


def test_health_check_answers_whatever_the_host():
    # Container and hosting health checks call it by IP or an internal name.
    response = make_client().get("/api/health", headers={"Host": "10.0.0.7:8000"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_check_still_refuses_remote_connections():
    response = make_client(base_url="http://192.168.1.20").get("/api/health")

    assert response.json()["code"] == "remote_access_disabled"


def test_foreign_origin_is_refused_even_with_client_header(client, dry_run_sender):
    response = client.post("/api/whatsapp/connect", headers={"Origin": "https://evil.example"})

    assert response.status_code == 403
    assert response.json()["code"] == "origin_not_allowed"
    assert not dry_run_sender.status().connected


def test_frontend_origin_is_allowed(client):
    response = client.post("/api/whatsapp/connect", headers={"Origin": FRONTEND})

    assert response.status_code == 202


def test_cors_preflight_allows_client_header_for_frontend_only(client):
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": f"{CLIENT_HEADER},content-type",
    }
    ok = client.options("/api/campaigns", headers={"Origin": FRONTEND, **preflight})
    evil = client.options("/api/campaigns", headers={"Origin": "https://evil.example", **preflight})

    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == FRONTEND
    assert CLIENT_HEADER.lower() in ok.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in ok.headers
    assert evil.status_code == 400
    assert "access-control-allow-origin" not in evil.headers


def test_connection_on_non_loopback_interface_is_refused(monkeypatch):
    """E.g. started with --host 0.0.0.0 and reached over the LAN."""
    monkeypatch.setattr(settings, "allowed_hosts", ["192.168.1.20"])
    lan = make_client(base_url="http://192.168.1.20")

    response = lan.get("/api/health")

    assert response.status_code == 403
    assert response.json()["code"] == "remote_access_disabled"


def test_allow_remote_opts_in_to_non_loopback_connections(monkeypatch):
    monkeypatch.setattr(settings, "allowed_hosts", ["192.168.1.20"])
    monkeypatch.setattr(settings, "allow_remote", True)
    lan = make_client(base_url="http://192.168.1.20")

    assert lan.get("/api/health").status_code == 200


# --- settings ------------------------------------------------------------------


def test_safe_defaults():
    defaults = Settings(_env_file=None)

    assert defaults.allow_remote is False
    assert set(defaults.allowed_hosts) == {"localhost", "127.0.0.1", "::1"}


@pytest.mark.parametrize(
    "origin",
    ["*", "localhost:5173", "ftp://localhost", "http://localhost:5173/app", "http://*.x.com"],
)
def test_invalid_frontend_origin_is_rejected(origin):
    with pytest.raises(ValidationError, match="frontend_origin"):
        Settings(_env_file=None, frontend_origin=origin)


def test_frontend_origin_trailing_slash_is_normalised():
    assert Settings(_env_file=None, frontend_origin=FRONTEND + "/").frontend_origin == FRONTEND


@pytest.mark.parametrize("hosts", [[], ["*"], ["localhost", " "]])
def test_invalid_allowed_hosts_are_rejected(hosts):
    with pytest.raises(ValidationError, match="allowed_hosts"):
        Settings(_env_file=None, allowed_hosts=hosts)


def test_allowed_hosts_read_from_environment_as_json(monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS", '["localhost", "broadcastflow.local"]')

    assert Settings(_env_file=None).allowed_hosts == ["localhost", "broadcastflow.local"]
