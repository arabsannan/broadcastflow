"""C11: filled-in messages have a maximum length, checked before sending."""

from app.db.repositories import campaigns
from app.models.schemas import MAX_MESSAGE_LENGTH, Contact
from app.services import import_service


def _import_with_note(note_lengths: list[int]) -> str:
    contacts = [
        Contact(name=f"P{i}", phone=f"+23324123456{i}", valid=True, fields={"note": "x" * n})
        for i, n in enumerate(note_lengths)
    ]
    return import_service.save_import("c.csv", contacts)


def test_preview_reports_messages_over_the_limit(client):
    import_id = _import_with_note([10, MAX_MESSAGE_LENGTH, MAX_MESSAGE_LENGTH - 3])

    preview = client.post(
        "/api/preview", json={"import_id": import_id, "template": "Hi {{note}}"}
    ).json()

    # "Hi " + note: only the second is over (the third is exactly at the limit).
    assert (preview["too_long"], preview["max_message_length"]) == (1, MAX_MESSAGE_LENGTH)


def test_campaign_with_a_too_long_message_is_refused_and_nothing_is_created(client):
    client.post("/api/whatsapp/connect")
    import_id = _import_with_note([10, MAX_MESSAGE_LENGTH])

    response = client.post("/api/campaigns", json={"import_id": import_id, "template": "{{note}}!"})

    assert response.status_code == 400
    assert response.json()["code"] == "message_too_long"
    assert "1 message(s)" in response.json()["detail"]
    assert campaigns.list_with_counts() == []


def test_messages_at_the_limit_are_allowed(client):
    client.post("/api/whatsapp/connect")
    import_id = _import_with_note([MAX_MESSAGE_LENGTH])

    response = client.post("/api/campaigns", json={"import_id": import_id, "template": "{{note}}"})

    assert response.status_code == 200
