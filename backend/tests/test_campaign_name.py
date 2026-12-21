"""The default campaign name uses local time, matching the "Created" column."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.models.schemas import MAX_CAMPAIGN_NAME_LENGTH, Contact
from app.services import campaign_service, import_service
from tests.helpers import connected_sender


def _create(name: str | None = None):
    import_id = import_service.save_import(
        "c.csv", [Contact(name="Ama", phone="+233241234567", valid=True)]
    )
    return campaign_service.create_campaign(import_id, "Hi", connected_sender(), name=name)


def test_default_name_uses_the_given_timezone():
    created = datetime(2026, 12, 19, 2, 5, tzinfo=UTC)
    new_york_winter = timezone(timedelta(hours=-5))

    assert campaign_service.default_campaign_name(created, new_york_winter) == (
        "Campaign Dec 18, 21:05"
    )


def test_default_name_in_utc_is_unchanged():
    created = datetime(2026, 12, 19, 2, 5, tzinfo=UTC)

    assert campaign_service.default_campaign_name(created, UTC) == "Campaign Dec 19, 02:05"


def test_created_campaign_is_named_in_this_computers_local_time():
    """Regression: the name was formatted in UTC (e.g. 02:05 for a 21:05 send)."""
    campaign = _create()

    local_created = campaign.created_at.astimezone()  # this machine's time zone
    assert campaign.name == f"Campaign {local_created:%b %d, %H:%M}"


def test_an_explicit_name_is_kept():
    assert _create("Sunday reminder").name == "Sunday reminder"


def test_surrounding_spaces_are_trimmed_from_an_explicit_name():
    assert _create("  Sunday reminder \n").name == "Sunday reminder"


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_a_blank_name_falls_back_to_the_default(blank):
    """Regression: a name of only spaces was stored as the campaign's name."""
    assert _create(blank).name.startswith("Campaign ")


def test_a_named_campaign_can_be_created_through_the_api(client):
    upload = client.post(
        "/api/upload", files={"file": ("c.csv", b"Name,Number\nAma,+233241234567\n", "text/csv")}
    ).json()
    client.post("/api/whatsapp/connect")

    response = client.post(
        "/api/campaigns",
        json={"import_id": upload["import_id"], "template": "Hi", "name": " Choir practice "},
    )

    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Choir practice"


def test_a_name_over_the_limit_is_rejected(client):
    response = client.post(
        "/api/campaigns",
        json={
            "import_id": "x" * 32,
            "template": "Hi",
            "name": "n" * (MAX_CAMPAIGN_NAME_LENGTH + 1),
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
