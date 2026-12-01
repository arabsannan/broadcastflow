import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db import connection
from app.main import app
from app.senders import factory
from app.senders.dry_run import DryRunSender
from app.senders.factory import get_sender
from app.services import campaign_service
from tests.helpers import make_client


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    """Every test gets its own empty, migrated SQLite file."""
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    yield
    connection.close_thread_connection()


@pytest.fixture(autouse=True)
def reset_app_state():
    """Isolate tests from the module-level in-memory state and singletons."""
    campaign_service._sessions.clear()
    campaign_service._campaigns.clear()
    factory._sender = None
    yield
    campaign_service._sessions.clear()
    campaign_service._campaigns.clear()
    factory._sender = None
    app.dependency_overrides.clear()


@pytest.fixture
def dry_run_sender() -> DryRunSender:
    return DryRunSender(delay_seconds=0)


@pytest.fixture
def client(dry_run_sender: DryRunSender) -> TestClient:
    """API client wired to an instant dry-run sender: no browser, no real sends."""
    app.dependency_overrides[get_sender] = lambda: dry_run_sender
    return make_client()
