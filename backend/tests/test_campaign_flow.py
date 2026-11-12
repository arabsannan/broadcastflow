"""
Campaign workflow tests, run entirely against non-browser senders.
"""

from app.models.schemas import Contact
from app.senders import SendError
from app.senders.dry_run import DryRunSender
from app.services import campaign_service

CSV = (
    "name,number\n"
    "Alice,+14155552671\n"
    "Bob,not-a-phone\n"
    "Carol,+442083661177\n"
)


class RecordingSender:
    """Test fake: records sends and fails for the given phone numbers."""

    def __init__(self, failing_phones: set[str] | None = None) -> None:
        self.failing_phones = failing_phones or set()
        self.sent: list[tuple[str, str]] = []

    def connect(self) -> bool:
        return True

    def is_connected(self) -> bool:
        return True

    def send(self, phone: str, message: str) -> None:
        if phone in self.failing_phones:
            raise SendError("chat not found")
        self.sent.append((phone, message))


def _start_campaign() -> tuple[str, str]:
    session_id = campaign_service.store_session(
        [
            Contact(name="Alice", phone="+14155552671", valid=True),
            Contact(name="Bob", phone="bad", valid=False, error="Country code required"),
            Contact(name="Carol", phone="+442083661177", valid=True),
        ]
    )
    campaign = campaign_service.create_campaign(session_id, "Test")
    return campaign.id, session_id


# --- Service level -------------------------------------------------------


def test_run_campaign_sends_rendered_messages_to_valid_contacts_only():
    campaign_id, session_id = _start_campaign()
    sender = RecordingSender()

    campaign_service.run_campaign(campaign_id, session_id, "Hi {{name}}", sender)

    assert sender.sent == [("+14155552671", "Hi Alice"), ("+442083661177", "Hi Carol")]
    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.total, campaign.sent, campaign.failed) == (
        "completed", 2, 2, 0,
    )
    assert campaign.current_contact is None
    assert campaign.last_error is None


def test_run_campaign_counts_contact_failures_and_continues():
    campaign_id, session_id = _start_campaign()
    sender = RecordingSender(failing_phones={"+14155552671"})

    campaign_service.run_campaign(campaign_id, session_id, "Hi {{name}}", sender)

    assert sender.sent == [("+442083661177", "Hi Carol")]
    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.failed) == ("completed", 1, 1)
    assert campaign.last_error == "+14155552671: chat not found"


def test_run_campaign_with_dry_run_sender_completes_without_a_browser():
    campaign_id, session_id = _start_campaign()
    sender = DryRunSender()
    sender.connect()

    campaign_service.run_campaign(campaign_id, session_id, "Hi {{name}}", sender)

    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.failed) == ("completed", 2, 0)


# --- Full API workflow (dry-run sender, see conftest.client) ---------------


def test_full_campaign_workflow_through_the_api(client):
    upload = client.post("/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")})
    assert upload.status_code == 200
    body = upload.json()
    assert (body["total"], body["valid_count"], body["invalid_count"]) == (3, 2, 1)
    session_id = body["session_id"]

    preview = client.post("/api/preview", json={"session_id": session_id, "template": "Hi {{name}}"})
    assert preview.status_code == 200
    assert [i["rendered_message"] for i in preview.json()["items"]] == ["Hi Alice", "Hi Carol"]

    assert client.get("/api/whatsapp/status").json()["connected"] is False
    connect = client.post("/api/whatsapp/connect")
    assert connect.json() == {"connected": True, "message": "Connected to WhatsApp Web"}
    assert client.get("/api/whatsapp/status").json()["connected"] is True

    created = client.post(
        "/api/campaigns", json={"session_id": session_id, "template": "Hi {{name}}", "name": "Demo"}
    )
    assert created.status_code == 200
    campaign_id = created.json()["id"]

    # TestClient runs background tasks before returning, so the run is finished.
    campaign = client.get(f"/api/campaigns/{campaign_id}").json()
    assert (campaign["status"], campaign["sent"], campaign["failed"], campaign["total"]) == (
        "completed", 2, 0, 2,
    )
    assert [c["id"] for c in client.get("/api/campaigns").json()] == [campaign_id]


def test_campaign_sent_while_disconnected_records_every_contact_as_failed(client):
    """Documents current behaviour; A8 will reject such campaigns up front."""
    session_id = client.post(
        "/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")}
    ).json()["session_id"]

    campaign_id = client.post(
        "/api/campaigns", json={"session_id": session_id, "template": "Hi"}
    ).json()["id"]

    campaign = client.get(f"/api/campaigns/{campaign_id}").json()
    assert (campaign["status"], campaign["sent"], campaign["failed"]) == ("completed", 0, 2)
    assert "not started" in campaign["last_error"]
