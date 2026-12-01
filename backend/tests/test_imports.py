"""C2: uploads are stored in the database as imports and expire when unused."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import NotFoundError
from app.db import connection
from app.db.repositories import campaigns, imports
from app.db.repositories.campaigns import CampaignRecord
from app.models.schemas import Contact
from app.services import import_service
from app.services.import_service import IMPORT_RETENTION
from tests.helpers import make_client

CSV = b"Name,Number\nAma,+233241234567\n"
AMA = Contact(name="Ama", phone="+233241234567", valid=True)
NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _import_created(import_id: str, age: timedelta) -> None:
    created = (NOW - age).isoformat(timespec="microseconds")
    imports.insert(import_id, "c.csv", created, [AMA])


def _campaign_using(import_id: str) -> None:
    campaigns.insert(
        CampaignRecord(
            id=f"campaign-{import_id}",
            import_id=import_id,
            name="T",
            template="Hi",
            status="completed",
            current_contact=None,
            last_error=None,
            created_at=NOW.isoformat(),
        )
    )


def test_upload_returns_import_id_not_session_id(client):
    body = client.post("/api/upload", files={"file": ("c.csv", CSV, "text/csv")}).json()

    assert "import_id" in body
    assert "session_id" not in body


def test_upload_survives_a_restart(client):
    import_id = client.post("/api/upload", files={"file": ("c.csv", CSV)}).json()["import_id"]
    connection.close_thread_connection()  # simulate the server process restarting
    connection.forget_migrated_paths()

    response = make_client().post("/api/preview", json={"import_id": import_id, "template": "Hi"})

    assert response.status_code == 200
    assert response.json()["items"][0]["name"] == "Ama"


def test_unknown_import_is_not_found():
    with pytest.raises(NotFoundError) as exc_info:
        import_service.get_import_contacts("missing")

    assert exc_info.value.code == "upload_not_found"


def test_expired_unused_imports_are_deleted():
    _import_created("old", IMPORT_RETENTION + timedelta(minutes=1))
    _import_created("recent", IMPORT_RETENTION - timedelta(minutes=1))

    assert import_service.delete_expired_imports(now=NOW) == 1

    assert imports.get_contacts("old") is None
    assert imports.get_contacts("recent") == [AMA]


def test_expired_import_used_by_a_campaign_is_kept():
    _import_created("used", IMPORT_RETENTION * 3)
    _campaign_using("used")

    assert import_service.delete_expired_imports(now=NOW) == 0
    assert imports.get_contacts("used") == [AMA]


def test_deleting_an_import_removes_its_contacts():
    _import_created("old", IMPORT_RETENTION * 2)

    import_service.delete_expired_imports(now=NOW)

    remaining = connection.get_connection().execute("SELECT COUNT(*) FROM import_contacts")
    assert remaining.fetchone()[0] == 0


def test_cleanup_runs_on_upload(client):
    imports.insert("ancient", "c.csv", "2000-01-01T00:00:00.000000+00:00", [AMA])

    client.post("/api/upload", files={"file": ("c.csv", CSV)})

    assert imports.get_contacts("ancient") is None


def test_cleanup_runs_on_startup():
    imports.insert("ancient", "c.csv", "2000-01-01T00:00:00.000000+00:00", [AMA])

    with make_client():  # entering the client runs the app's startup hook
        pass

    assert imports.get_contacts("ancient") is None
