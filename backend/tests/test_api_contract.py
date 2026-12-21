"""E2: every endpoint has a success case and at least one failure case."""

import pytest

from app.db.repositories import recipients
from app.services import campaign_service
from tests.helpers import connected_sender

CSV = b"Name,Number\nAma,+233241234567\n"


def _upload(client) -> str:
    response = client.post("/api/upload", files={"file": ("c.csv", CSV, "text/csv")})
    return response.json()["import_id"]


def _campaign(client) -> str:
    import_id = _upload(client)
    client.post("/api/whatsapp/connect")
    response = client.post("/api/campaigns", json={"import_id": import_id, "template": "Hi"})
    return response.json()["id"]


def _pending_campaign(client) -> str:
    """An active campaign that hasn't started running yet."""
    return campaign_service.create_campaign(_upload(client), "Hi", connected_sender()).id


def _cancelled_campaign(client) -> str:
    """Stopped before sending: every recipient still pending (resumable)."""
    campaign_id = _pending_campaign(client)
    campaign_service.cancel_campaign(campaign_id)
    client.post("/api/whatsapp/connect")
    return campaign_id


def _campaign_with_a_failure(client) -> str:
    campaign_id = _cancelled_campaign(client)
    (recipient,) = recipients.list_for_campaign(campaign_id)
    recipients.set_status(recipient.id, "failed", "not on WhatsApp")
    return campaign_id


SUCCESS_CASES = {
    "health": lambda c: c.get("/api/health"),
    "config": lambda c: c.get("/api/config"),
    "upload": lambda c: c.post("/api/upload", files={"file": ("c.csv", CSV, "text/csv")}),
    "preview": lambda c: c.post(
        "/api/preview", json={"import_id": _upload(c), "template": "Hi {{name}}"}
    ),
    "connect": lambda c: c.post("/api/whatsapp/connect"),
    "status": lambda c: c.get("/api/whatsapp/status"),
    "disconnect": lambda c: c.post("/api/whatsapp/disconnect"),
    "create campaign": lambda c: (
        c.post("/api/whatsapp/connect"),
        c.post("/api/campaigns", json={"import_id": _upload(c), "template": "Hi"}),
    )[1],
    "list campaigns": lambda c: c.get("/api/campaigns"),
    "get campaign": lambda c: c.get(f"/api/campaigns/{_campaign(c)}"),
    "list recipients": lambda c: c.get(f"/api/campaigns/{_campaign(c)}/recipients"),
    "cancel": lambda c: c.post(f"/api/campaigns/{_pending_campaign(c)}/cancel"),
    "resume": lambda c: c.post(f"/api/campaigns/{_cancelled_campaign(c)}/resume"),
    "retry": lambda c: c.post(f"/api/campaigns/{_campaign_with_a_failure(c)}/retry"),
    "export": lambda c: c.get(f"/api/campaigns/{_campaign(c)}/export.csv"),
}

FAILURE_CASES = {
    "health": (lambda c: c.post("/api/health"), 405, "method_not_allowed"),
    "config": (lambda c: c.get("/api/config", headers={"Host": "evil.com"}), 400, "invalid_host"),
    "upload": (
        lambda c: c.post("/api/upload", files={"file": ("c.txt", b"x", "text/plain")}),
        400,
        "unsupported_file_type",
    ),
    "preview": (
        lambda c: c.post("/api/preview", json={"import_id": "missing", "template": "Hi"}),
        404,
        "upload_not_found",
    ),
    "connect": (
        lambda c: c.post("/api/whatsapp/connect", headers={"Origin": "https://evil.example"}),
        403,
        "origin_not_allowed",
    ),
    "status": (
        lambda c: c.get("/api/whatsapp/status", headers={"Host": "evil.com"}),
        400,
        "invalid_host",
    ),
    "disconnect": (
        lambda c: (_pending_campaign(c), c.post("/api/whatsapp/disconnect"))[1],
        409,
        "campaign_in_progress",
    ),
    "create campaign": (
        lambda c: c.post("/api/campaigns", json={"import_id": _upload(c), "template": "Hi"}),
        409,
        "whatsapp_not_connected",
    ),
    "list campaigns": (
        lambda c: c.get("/api/campaigns", headers={"Host": "evil.com"}),
        400,
        "invalid_host",
    ),
    "get campaign": (lambda c: c.get("/api/campaigns/nope"), 404, "campaign_not_found"),
    "list recipients": (
        lambda c: c.get("/api/campaigns/nope/recipients"),
        404,
        "campaign_not_found",
    ),
    "cancel": (lambda c: c.post("/api/campaigns/nope/cancel"), 404, "campaign_not_found"),
    "resume": (
        lambda c: c.post(f"/api/campaigns/{_campaign(c)}/resume"),
        409,
        "invalid_campaign_transition",
    ),
    "retry": (
        lambda c: c.post(f"/api/campaigns/{_campaign(c)}/retry"),
        400,
        "no_failed_recipients",
    ),
    "export": (lambda c: c.get("/api/campaigns/nope/export.csv"), 404, "campaign_not_found"),
}


def test_every_endpoint_is_in_both_tables(client):
    paths = client.app.openapi()["paths"]
    operations = [(method, path) for path, item in paths.items() for method in item]
    assert len(operations) == len(SUCCESS_CASES) == len(FAILURE_CASES)


@pytest.mark.parametrize("name", SUCCESS_CASES)
def test_endpoint_success(client, name):
    response = SUCCESS_CASES[name](client)

    assert response.status_code < 300, response.text


@pytest.mark.parametrize("name", FAILURE_CASES)
def test_endpoint_failure(client, name):
    call, status, code = FAILURE_CASES[name]

    response = call(client)

    assert response.status_code == status
    assert response.json()["code"] == code


def test_config_exposes_only_what_the_ui_needs(client, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.sender", "selenium")
    monkeypatch.setattr("app.core.config.settings.message_delay_seconds", 4.5)
    monkeypatch.setattr("app.core.config.settings.max_upload_bytes", 1000)

    assert client.get("/api/config").json() == {
        "mode": "local",
        "sender": "selenium",
        "message_delay_seconds": 4.5,
        "max_template_length": 4096,
        "max_campaign_name_length": 100,
        "max_message_length": 4096,
        "max_upload_bytes": 1000,
        "max_contacts": 5000,
    }
