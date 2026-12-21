"""C1: SQLite connection, migrations, constraints and repositories."""

import sqlite3
import threading

import pytest

from app.core.config import BACKEND_DIR, DEFAULT_DB_PATH, Settings, settings
from app.db import connection
from app.db.connection import available_migrations, get_connection, migrate, schema_version
from app.db.repositories import campaigns, imports, recipients
from app.db.repositories.campaigns import CampaignRecord
from app.db.repositories.recipients import NewRecipient
from app.models.schemas import Contact

LATEST = available_migrations()[-1][0]


def _campaign(campaign_id="c1", status="pending", created_at="2026-01-01") -> CampaignRecord:
    return CampaignRecord(
        id=campaign_id,
        import_id=None,
        name="Test",
        template="Hi {{name}}",
        status=status,
        current_contact=None,
        last_error=None,
        created_at=created_at,
    )


def _tables(db: sqlite3.Connection) -> set[str]:
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


# --- connection and migrations --------------------------------------------


def test_fresh_database_is_created_and_migrated(tmp_path, monkeypatch):
    path = tmp_path / "nested" / "fresh.db"
    monkeypatch.setattr(settings, "db_path", path)

    db = get_connection()

    assert path.exists()
    assert schema_version(db) == LATEST
    assert {"imports", "import_contacts", "campaigns", "recipients"} <= _tables(db)


def test_pragmas_are_set():
    db = get_connection()

    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_migrate_is_idempotent_on_an_up_to_date_database():
    db = get_connection()

    assert migrate(db) == LATEST
    assert schema_version(db) == LATEST


def test_failed_migration_leaves_database_unchanged(tmp_path, monkeypatch):
    (tmp_path / "001_good.sql").write_text("CREATE TABLE a (x INTEGER);", encoding="utf-8")
    (tmp_path / "002_bad.sql").write_text(
        "CREATE TABLE b (x INTEGER); INSERT INTO missing VALUES (1);", encoding="utf-8"
    )
    monkeypatch.setattr(connection, "MIGRATIONS_DIR", tmp_path)
    db = sqlite3.connect(tmp_path / "m.db", isolation_level=None)

    with pytest.raises(sqlite3.OperationalError):
        migrate(db)

    assert schema_version(db) == 1
    assert _tables(db) == {"a"}
    db.close()


def test_badly_named_migration_is_refused(tmp_path, monkeypatch):
    (tmp_path / "1_initial.sql").write_text("", encoding="utf-8")
    monkeypatch.setattr(connection, "MIGRATIONS_DIR", tmp_path)

    with pytest.raises(RuntimeError, match="Badly named"):
        available_migrations()


def test_each_thread_gets_its_own_connection():
    main = get_connection()
    seen: list[sqlite3.Connection] = []
    worker = threading.Thread(target=lambda: seen.append(get_connection()))
    worker.start()
    worker.join()

    assert seen and seen[0] is not main
    assert get_connection() is main


def test_data_survives_a_restart():
    imports.insert("imp1", "c.csv", "2026-01-01", [Contact(name="Ama", phone="+1", valid=True)])
    connection.close_thread_connection()  # simulate the process going away
    connection.forget_migrated_paths()

    assert imports.get_contacts("imp1") == [Contact(name="Ama", phone="+1", valid=True)]


def test_transaction_rolls_back_on_error():
    with pytest.raises(RuntimeError), connection.transaction() as db:
        db.execute("INSERT INTO imports (id, filename, created_at) VALUES ('x', 'f', 't')")
        raise RuntimeError("boom")

    assert imports.get_contacts("x") is None


def test_db_path_setting_defaults_and_resolves():
    assert Settings(_env_file=None).db_path == DEFAULT_DB_PATH
    assert Settings(_env_file=None, db_path="").db_path == DEFAULT_DB_PATH
    assert Settings(_env_file=None, db_path="tmp/x.db").db_path == BACKEND_DIR / "tmp" / "x.db"


# --- constraints ---------------------------------------------------------------


def test_invalid_campaign_status_is_rejected():
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        campaigns.insert(_campaign(status="exploded"))


def test_duplicate_recipient_is_rejected():
    campaigns.insert(_campaign())

    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        recipients.insert_many("c1", [NewRecipient("A", "+1", "m"), NewRecipient("B", "+1", "m")])


def test_invalid_recipient_status_is_rejected():
    campaigns.insert(_campaign())
    recipients.insert_many("c1", [NewRecipient("A", "+1", "m")])
    (row,) = recipients.list_for_campaign("c1")

    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        recipients.set_status(row.id, "lost")  # type: ignore[arg-type]


def test_recipient_needs_an_existing_campaign():
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        recipients.insert_many("missing", [NewRecipient("A", "+1", "m")])


def test_deleting_a_campaign_deletes_its_recipients():
    campaigns.insert(_campaign())
    recipients.insert_many("c1", [NewRecipient("A", "+1", "m")])

    get_connection().execute("DELETE FROM campaigns WHERE id = 'c1'")

    assert recipients.count_for_campaign("c1") == 0


# --- repositories -------------------------------------------------------------


def test_import_contacts_keep_order_and_fields():
    contacts = [
        Contact(name="Ama", phone="+233241234567", valid=True),
        Contact(name="Bad", phone="12", valid=False, error="Country code required"),
    ]
    imports.insert("imp1", "c.csv", "2026-01-01", contacts)

    assert imports.get_contacts("imp1") == contacts
    assert imports.get_contacts("missing") is None


def test_campaign_insert_get_update_list():
    campaigns.insert(_campaign("old", created_at="2026-01-01"))
    campaigns.insert(_campaign("new", created_at="2026-02-01"))

    campaigns.update("old", status="running", current_contact="Ama")

    old = campaigns.get("old")
    assert old is not None and old.status == "running" and old.current_contact == "Ama"
    assert [c.campaign.id for c in campaigns.list_with_counts()] == ["new", "old"]
    assert campaigns.get("missing") is None


def test_campaign_update_refuses_other_columns():
    campaigns.insert(_campaign())

    with pytest.raises(ValueError):
        campaigns.update("c1", template="changed")


@pytest.mark.parametrize(
    ("status", "active"),
    [("pending", True), ("running", True), ("completed", False), ("interrupted", False)],
)
def test_has_active(status, active):
    campaigns.insert(_campaign(status=status))

    assert campaigns.has_active() is active


def test_recipients_listing_filtering_and_counts():
    campaigns.insert(_campaign("c1"))
    campaigns.insert(_campaign("c2"))
    recipients.insert_many("c1", [NewRecipient(f"R{i}", f"+{i}", f"Hi R{i}") for i in range(5)])
    recipients.insert_many("c2", [NewRecipient("X", "+9", "Hi X")])
    first, second, *_ = recipients.list_for_campaign("c1")
    recipients.set_status(first.id, "sent")
    recipients.set_status(second.id, "failed", "not on WhatsApp")

    assert [r.name for r in recipients.list_for_campaign("c1", limit=2, offset=1)] == ["R1", "R2"]
    (failed,) = recipients.list_for_campaign("c1", status="failed")
    assert failed.error == "not on WhatsApp" and failed.message == "Hi R1"
    assert recipients.count_for_campaign("c1") == 5
    assert recipients.count_for_campaign("c1", "pending") == 3


def test_close_all_connections_closes_worker_connections_and_reopens_on_use():
    worker_connections: list[sqlite3.Connection] = []
    worker = threading.Thread(target=lambda: worker_connections.append(get_connection()))
    worker.start()
    worker.join()
    main = get_connection()

    connection.close_all_connections()

    for closed in (worker_connections[0], main):
        with pytest.raises(sqlite3.ProgrammingError):
            closed.execute("SELECT 1")
    reopened = get_connection()
    assert reopened is not main
    assert reopened.execute("SELECT 1").fetchone()[0] == 1
