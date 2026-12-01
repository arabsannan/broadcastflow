"""E2: every endpoint has a success case and at least one failure case."""

import pytest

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


def _pending_campaign(client) -> None:
    """An active campaign that hasn't started running yet."""
    campaign_service.create_campaign(_upload(client), "Hi", connected_sender())


SUCCESS_CASES = {
    "health": lambda c: c.get("/api/health"),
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
}

FAILURE_CASES = {
    "health": (lambda c: c.get("/api/health", headers={"Host": "evil.com"}), 400, "invalid_host"),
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
