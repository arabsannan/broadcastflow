"""
Campaign workflow tests, run entirely against non-browser senders.
"""

import logging
import threading

import pytest

from app.db.connection import get_connection
from app.models.schemas import Contact
from app.senders import FatalSendError, SendError, SenderStatus
from app.senders.dry_run import DryRunSender
from app.services import campaign_service, import_service
from tests.helpers import connected_sender

ALICE = "+14155552671"
CAROL = "+442083661177"

CSV = "name,number\nAlice,+14155552671\nBob,not-a-phone\nCarol,+442083661177\n"


class RecordingSender:
    """Test fake: records every attempt and raises the configured error per phone."""

    def __init__(self, errors: dict[str, BaseException] | None = None) -> None:
        self.errors = errors or {}
        self.attempted: list[str] = []
        self.sent: list[tuple[str, str]] = []

    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def status(self) -> SenderStatus:
        return SenderStatus("connected", "Connected")

    def send(self, phone: str, message: str) -> None:
        self.attempted.append(phone)
        if phone in self.errors:
            raise self.errors[phone]
        self.sent.append((phone, message))


def _start_campaign() -> tuple[str, str]:
    import_id = import_service.save_import(
        "contacts.csv",
        [
            Contact(name="Alice", phone="+14155552671", valid=True),
            Contact(name="Bob", phone="bad", valid=False, error="Country code required"),
            Contact(name="Carol", phone="+442083661177", valid=True),
        ],
    )
    campaign = campaign_service.create_campaign(
        import_id, "Hi {{name}}", connected_sender(), name="Test"
    )
    return campaign.id, import_id


# --- Service level -------------------------------------------------------


def test_run_campaign_sends_rendered_messages_to_valid_contacts_only():
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender()

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    assert sender.sent == [(ALICE, "Hi Alice"), (CAROL, "Hi Carol")]
    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.total, campaign.sent, campaign.failed) == (
        "completed",
        2,
        2,
        0,
    )
    assert campaign.current_contact is None
    assert campaign.last_error is None


def test_run_campaign_counts_contact_failures_and_continues():
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender(errors={ALICE: SendError("chat not found")})

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    assert sender.sent == [(CAROL, "Hi Carol")]
    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.failed) == ("completed", 1, 1)
    assert campaign.last_error == f"{ALICE}: chat not found"


def test_fatal_sender_error_stops_campaign_and_marks_it_failed():
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender(errors={ALICE: FatalSendError("browser closed")})

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    assert sender.attempted == [ALICE]  # Carol is never attempted
    campaign = campaign_service.get_campaign(campaign_id)
    # Not-attempted contacts are neither sent nor failed: total - sent - failed = 2.
    assert (campaign.status, campaign.total, campaign.sent, campaign.failed) == ("failed", 2, 0, 0)
    assert campaign.last_error == "Campaign stopped: browser closed"
    assert campaign.current_contact is None


def test_fatal_error_after_some_sends_keeps_accurate_counts():
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender(errors={CAROL: FatalSendError("session lost")})

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.failed) == ("failed", 1, 0)


def test_unexpected_exception_marks_campaign_failed_without_leaking_details(caplog):
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender(errors={ALICE: RuntimeError("internal secret detail")})

    with caplog.at_level(logging.ERROR, logger="app.services.campaign_service"):
        campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    campaign = campaign_service.get_campaign(campaign_id)
    assert campaign.status == "failed"
    assert campaign.last_error == "Campaign stopped by an unexpected error. See server logs."
    assert "internal secret detail" not in campaign.last_error
    assert campaign.current_contact is None
    # The full traceback is kept server-side for diagnosis.
    assert "internal secret detail" in caplog.text


def test_missing_upload_session_marks_campaign_failed():
    campaign_id, import_id = _start_campaign()
    get_connection().execute("DELETE FROM imports WHERE id = ?", (import_id,))

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", RecordingSender())

    assert campaign_service.get_campaign(campaign_id).status == "failed"


def test_interrupt_still_leaves_campaign_in_a_terminal_state():
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender(errors={ALICE: KeyboardInterrupt()})

    with pytest.raises(KeyboardInterrupt):
        campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    campaign = campaign_service.get_campaign(campaign_id)
    assert campaign.status == "failed"
    assert campaign.current_contact is None


def test_run_campaign_with_dry_run_sender_completes_without_a_browser():
    campaign_id, import_id = _start_campaign()
    sender = DryRunSender()
    sender.connect()

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.failed) == ("completed", 2, 0)


# --- Full API workflow (dry-run sender, see conftest.client) ---------------


def test_full_campaign_workflow_through_the_api(client):
    upload = client.post("/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")})
    assert upload.status_code == 200
    body = upload.json()
    assert (body["total"], body["valid_count"], body["invalid_count"]) == (3, 2, 1)
    import_id = body["import_id"]

    preview = client.post("/api/preview", json={"import_id": import_id, "template": "Hi {{name}}"})
    assert preview.status_code == 200
    assert [i["rendered_message"] for i in preview.json()["items"]] == ["Hi Alice", "Hi Carol"]

    assert client.get("/api/whatsapp/status").json()["state"] == "disconnected"
    connect = client.post("/api/whatsapp/connect")
    assert connect.status_code == 202
    assert connect.json()["state"] == "connected"  # the dry-run sender connects instantly
    status = client.get("/api/whatsapp/status").json()
    assert (status["state"], status["connected"]) == ("connected", True)

    created = client.post(
        "/api/campaigns", json={"import_id": import_id, "template": "Hi {{name}}", "name": "Demo"}
    )
    assert created.status_code == 200
    campaign_id = created.json()["id"]

    # TestClient runs background tasks before returning, so the run is finished.
    campaign = client.get(f"/api/campaigns/{campaign_id}").json()
    assert (campaign["status"], campaign["sent"], campaign["failed"], campaign["total"]) == (
        "completed",
        2,
        0,
        2,
    )
    assert [c["id"] for c in client.get("/api/campaigns").json()] == [campaign_id]


# --- A8: checks before a campaign is created -----------------------------------


ALL_INVALID_CSV = "name,number\nBob,not-a-phone\n"


@pytest.mark.parametrize(
    ("csv", "template", "connect", "status", "code"),
    [
        (CSV, "Hi {{name}}", False, 409, "whatsapp_not_connected"),
        (CSV, "", True, 400, "empty_template"),
        (CSV, "   \n ", True, 400, "empty_template"),
        (CSV, "Hi {{name}}, order {{order_id}}", True, 400, "unknown_placeholders"),
        (ALL_INVALID_CSV, "Hi {{name}}", True, 400, "no_valid_contacts"),
    ],
)
def test_campaign_is_refused_before_creation_when_it_cannot_be_sent(
    client, csv, template, connect, status, code
):
    if connect:
        client.post("/api/whatsapp/connect")
    import_id = client.post(
        "/api/upload", files={"file": ("contacts.csv", csv, "text/csv")}
    ).json()["import_id"]

    response = client.post("/api/campaigns", json={"import_id": import_id, "template": template})

    assert response.status_code == status
    assert response.json()["code"] == code
    assert client.get("/api/campaigns").json() == []  # nothing was created


def test_unknown_placeholder_error_names_the_fields(client):
    client.post("/api/whatsapp/connect")
    import_id = client.post(
        "/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")}
    ).json()["import_id"]

    response = client.post(
        "/api/campaigns", json={"import_id": import_id, "template": "Hi {{ Order_ID }}"}
    )

    assert response.json()["detail"] == (
        "Your template uses fields your contacts don't have: {{Order_ID}}. "
        "Available fields: {{name}}, {{phone}}."
    )


def test_placeholders_are_case_insensitive_and_allowed(client):
    client.post("/api/whatsapp/connect")
    import_id = client.post(
        "/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")}
    ).json()["import_id"]

    response = client.post(
        "/api/campaigns", json={"import_id": import_id, "template": "Hi {{ NAME }} ({{phone}})"}
    )

    assert response.status_code == 200


def test_disconnecting_after_creation_still_stops_the_campaign_cleanly():
    """A2 safety net: WhatsApp can drop between the A8 checks and sending."""
    campaign_id, import_id = _start_campaign()
    sender = connected_sender()
    sender.disconnect()

    campaign_service.run_campaign(campaign_id, import_id, "Hi {{name}}", sender)

    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.failed) == ("failed", 0, 0)
    assert campaign.last_error == "Campaign stopped: WhatsApp session not started"


# --- A3: only one campaign at a time -------------------------------------------


def test_new_campaign_is_rejected_while_another_is_active():
    campaign_id, import_id = _start_campaign()  # pending, not yet run

    with pytest.raises(campaign_service.CampaignAlreadyRunningError):
        campaign_service.create_campaign(
            import_id, "Hi {{name}}", connected_sender(), name="Second"
        )

    campaign_service.run_campaign(campaign_id, import_id, "Hi", RecordingSender())
    assert (
        campaign_service.create_campaign(
            import_id, "Hi {{name}}", connected_sender(), name="After"
        ).status
        == "pending"
    )


def test_failed_campaign_does_not_block_the_next_one():
    campaign_id, import_id = _start_campaign()
    sender = RecordingSender(errors={ALICE: FatalSendError("browser closed")})
    campaign_service.run_campaign(campaign_id, import_id, "Hi", sender)

    assert (
        campaign_service.create_campaign(
            import_id, "Hi {{name}}", connected_sender(), name="Retry"
        ).status
        == "pending"
    )


def test_concurrent_create_requests_start_exactly_one_campaign():
    import_id = import_service.save_import(
        "contacts.csv", [Contact(name="Alice", phone=ALICE, valid=True)]
    )
    attempts = 10
    barrier = threading.Barrier(attempts)
    outcomes: list[str] = []

    def create() -> None:
        barrier.wait()
        try:
            campaign_service.create_campaign(import_id, "Hi {{name}}", connected_sender())
            outcomes.append("created")
        except campaign_service.CampaignAlreadyRunningError:
            outcomes.append("rejected")

    threads = [threading.Thread(target=create) for _ in range(attempts)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert outcomes.count("created") == 1
    assert outcomes.count("rejected") == attempts - 1
    assert len(campaign_service.list_campaigns()) == 1


def test_api_returns_409_while_a_campaign_is_active(client):
    client.post("/api/whatsapp/connect")
    import_id = client.post(
        "/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")}
    ).json()["import_id"]
    campaign_service.create_campaign(
        import_id, "Hi {{name}}", connected_sender(), name="Already running"
    )

    response = client.post("/api/campaigns", json={"import_id": import_id, "template": "Hi"})

    assert response.status_code == 409
    assert response.json()["code"] == "campaign_in_progress"
    assert "campaign is still sending" in response.json()["detail"]
    assert len(client.get("/api/campaigns").json()) == 1
