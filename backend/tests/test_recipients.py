"""C3: every recipient is tracked individually."""

import pytest

from app.db.connection import get_connection
from app.db.repositories import campaigns, recipients
from app.models.schemas import Contact
from app.senders import SendError
from app.services import campaign_runner, campaign_service, import_service
from tests.helpers import connected_sender
from tests.test_campaign_flow import RecordingSender

PEOPLE = [
    ("Ama", "+233241234567"),
    ("Kofi", "+233201234567"),
    ("Esi", "+233241234568"),
    ("Yaw", "+233241234569"),
]


def _campaign(template: str = "Hi {{name}}, your number is {{phone}}") -> str:
    contacts = [Contact(name=n, phone=p, valid=True) for n, p in PEOPLE]
    contacts.append(Contact(name="Bad", phone="12", valid=False, error="Invalid"))
    import_id = import_service.save_import("c.csv", contacts)
    return campaign_service.create_campaign(import_id, template, connected_sender()).id


def _run(campaign_id: str, errors: dict[str, BaseException] | None = None) -> None:
    campaign_runner.run_campaign(campaign_id, RecordingSender(errors=errors))


def test_valid_contacts_are_snapshotted_with_their_filled_in_message():
    campaign_id = _campaign()

    rows = recipients.list_for_campaign(campaign_id)

    assert [(r.name, r.phone, r.status) for r in rows] == [(n, p, "pending") for n, p in PEOPLE]
    assert rows[0].message == "Hi Ama, your number is +233241234567"


def test_campaign_stores_its_template():
    campaign_id = _campaign("Hello {{name}}")

    record = campaigns.get(campaign_id)

    assert record is not None and record.template == "Hello {{name}}"


def test_each_recipient_outcome_is_recorded():
    campaign_id = _campaign()

    _run(campaign_id, errors={"+233201234567": SendError("not on WhatsApp")})

    outcomes = {r.name: (r.status, r.error) for r in recipients.list_for_campaign(campaign_id)}
    assert outcomes == {
        "Ama": ("sent", None),
        "Kofi": ("failed", "not on WhatsApp"),
        "Esi": ("sent", None),
        "Yaw": ("sent", None),
    }


@pytest.mark.parametrize(
    "errors",
    [
        {},
        {"+233201234567": SendError("x")},
        {"+233241234568": SendError("x"), "+233241234569": SendError("y")},
    ],
)
def test_campaign_counts_always_equal_recipient_statuses(errors):
    campaign_id = _campaign()

    _run(campaign_id, errors=errors)

    campaign = campaign_service.get_campaign(campaign_id)
    rows = recipients.list_for_campaign(campaign_id)
    assert campaign.total == len(rows)
    assert campaign.sent == sum(r.status == "sent" for r in rows)
    assert campaign.failed == sum(r.status == "failed" for r in rows)


def _count_queries(action) -> int:
    statements: list[str] = []
    db = get_connection()
    db.set_trace_callback(statements.append)
    try:
        action()
    finally:
        db.set_trace_callback(None)
    return sum(s.lstrip().upper().startswith("SELECT") for s in statements)


@pytest.mark.parametrize("campaign_count", [1, 6])
def test_listing_campaigns_is_one_query_however_many_exist(campaign_count):
    for _ in range(campaign_count):
        _run(_campaign())

    assert _count_queries(campaign_service.list_campaigns) == 1
    assert len(campaign_service.list_campaigns()) == campaign_count


# --- API ----------------------------------------------------------------------


def test_recipients_endpoint_pages_and_filters(client):
    campaign_id = _campaign()
    _run(campaign_id, errors={"+233201234567": SendError("not on WhatsApp")})

    page = client.get(f"/api/campaigns/{campaign_id}/recipients?limit=2&offset=1").json()
    failed = client.get(f"/api/campaigns/{campaign_id}/recipients?status=failed").json()

    assert [r["name"] for r in page["items"]] == ["Kofi", "Esi"]
    assert (page["total"], page["limit"], page["offset"]) == (4, 2, 1)
    assert failed == {
        "items": [
            {
                "name": "Kofi",
                "phone": "+233201234567",
                "status": "failed",
                "error": "not on WhatsApp",
            }
        ],
        "total": 1,
        "limit": 100,
        "offset": 0,
    }


@pytest.mark.parametrize("query", ["status=lost", "limit=0", "limit=501", "offset=-1", "limit=abc"])
def test_recipients_endpoint_rejects_bad_parameters(client, query):
    campaign_id = _campaign()

    response = client.get(f"/api/campaigns/{campaign_id}/recipients?{query}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_campaign_response_keeps_every_existing_field(client):
    campaign_id = _campaign()
    _run(campaign_id)

    campaign = client.get(f"/api/campaigns/{campaign_id}").json()

    assert set(campaign) >= {
        "id",
        "name",
        "status",
        "total",
        "sent",
        "failed",
        "current_contact",
        "created_at",
        "last_error",
    }
    assert (campaign["total"], campaign["sent"], campaign["failed"]) == (4, 4, 0)


class UnconfirmingSender(RecordingSender):
    """Sends go out but WhatsApp never shows a tick for Kofi."""

    def send(self, phone: str, message: str) -> bool:
        super().send(phone, message)
        return phone != "+233201234567"


def test_unconfirmed_sends_are_recorded_and_counted_separately(client):
    campaign_id = _campaign()

    campaign_runner.run_campaign(campaign_id, UnconfirmingSender())

    statuses = {r.name: r.status for r in recipients.list_for_campaign(campaign_id)}
    assert statuses["Kofi"] == "sent_unconfirmed"
    assert statuses["Ama"] == "sent"
    campaign = client.get(f"/api/campaigns/{campaign_id}").json()
    assert (campaign["status"], campaign["sent"], campaign["unconfirmed"], campaign["failed"]) == (
        "completed",
        4,
        1,
        0,
    )
