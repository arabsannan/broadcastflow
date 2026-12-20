"""F2: the public demo (APP_MODE=demo) can never send, masks numbers and
deletes old data."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.config import DEMO_MAX_CONTACTS, Settings, settings
from app.db.repositories import campaigns, imports, recipients
from app.models.schemas import Contact
from app.senders import factory
from app.senders.dry_run import DryRunSender
from app.services import campaign_service, demo_service, import_service
from tests.helpers import connected_sender, make_client
from tests.test_config import clean_env  # noqa: F401 - fixture

PEOPLE = [("Ama", "+233241234567"), ("Kofi", "+233201234567")]


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setattr(settings, "app_mode", "demo")


def _campaign(status: str = "completed") -> tuple[str, str]:
    """A campaign in `status`; returns (campaign id, import id)."""
    contacts = [Contact(name=n, phone=p, valid=True) for n, p in PEOPLE]
    import_id = import_service.save_import("c.csv", contacts)
    campaign_id = campaign_service.create_campaign(import_id, "Hi {{name}}", connected_sender()).id
    campaigns.update(campaign_id, status=status)
    return campaign_id, import_id


# --- settings ---------------------------------------------------------------------


@pytest.mark.usefixtures("clean_env")
def test_demo_mode_uses_the_dry_run_sender_by_default():
    assert Settings(_env_file=None, app_mode="demo").sender == "dry_run"


@pytest.mark.usefixtures("clean_env")
def test_demo_mode_refuses_to_start_with_the_real_sender():
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, app_mode="demo", sender="selenium")

    assert "the demo never sends" in str(exc_info.value)


@pytest.mark.usefixtures("clean_env")
@pytest.mark.parametrize(("configured", "effective"), [(5000, DEMO_MAX_CONTACTS), (10, 10)])
def test_demo_mode_caps_the_number_of_contacts(configured, effective):
    loaded = Settings(_env_file=None, app_mode="demo", max_contacts=configured)

    assert loaded.max_contacts == effective


@pytest.mark.usefixtures("clean_env")
def test_local_mode_keeps_its_settings():
    loaded = Settings(_env_file=None, sender="selenium", max_contacts=5000)

    assert (loaded.app_mode, loaded.sender, loaded.max_contacts) == ("local", "selenium", 5000)


@pytest.mark.usefixtures("clean_env")
def test_an_unknown_mode_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_mode="production")


def test_the_sender_factory_never_builds_the_real_sender_in_demo_mode(demo, monkeypatch):
    # Even if the sender setting were changed after startup.
    monkeypatch.setattr(settings, "sender", "selenium")

    assert isinstance(factory.get_sender(), DryRunSender)


def test_config_tells_the_ui_it_is_the_demo(client, demo, monkeypatch):
    monkeypatch.setattr(settings, "max_contacts", DEMO_MAX_CONTACTS)

    config = client.get("/api/config").json()

    assert (config["mode"], config["max_contacts"]) == ("demo", DEMO_MAX_CONTACTS)


# --- masking ------------------------------------------------------------------------


def test_demo_masks_numbers_in_campaign_results(client, demo):
    campaign_id, _ = _campaign()

    items = client.get(f"/api/campaigns/{campaign_id}/recipients").json()["items"]
    export = client.get(f"/api/campaigns/{campaign_id}/export.csv").text

    assert [i["phone"] for i in items] == ["+23324****567", "+23320****567"]
    assert "+233241234567" not in export and "+23324****567" in export


def test_local_mode_shows_full_numbers(client):
    campaign_id, _ = _campaign()

    items = client.get(f"/api/campaigns/{campaign_id}/recipients").json()["items"]

    assert [i["phone"] for i in items] == [p for _, p in PEOPLE]


def test_masking_does_not_change_what_is_stored(demo):
    campaign_id, _ = _campaign()

    campaign_service.list_recipients(campaign_id, None, 10, 0)

    assert {r.phone for r in recipients.list_for_campaign(campaign_id)} == {p for _, p in PEOPLE}


# --- cleanup ------------------------------------------------------------------------


def _later(hours: float) -> datetime:
    return datetime.now(UTC) + timedelta(hours=hours)


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled", "interrupted"])
def test_cleanup_deletes_old_stopped_campaigns_with_their_upload(status):
    campaign_id, import_id = _campaign(status)

    assert demo_service.purge_old_data(now=_later(2)) == (1, 1)
    assert campaigns.get(campaign_id) is None
    assert recipients.list_for_campaign(campaign_id) == []
    assert imports.get_contacts(import_id) is None


@pytest.mark.parametrize("status", ["pending", "running"])
def test_cleanup_never_deletes_an_active_campaign(status):
    campaign_id, import_id = _campaign(status)

    assert demo_service.purge_old_data(now=_later(2)) == (0, 0)
    assert campaigns.get(campaign_id) is not None
    assert imports.get_contacts(import_id) is not None


def test_cleanup_keeps_recent_data():
    campaign_id, _ = _campaign()
    unused_upload = import_service.save_import("u.csv", [Contact(name="A", phone="+1", valid=True)])

    assert demo_service.purge_old_data(now=_later(0.5)) == (0, 0)
    assert campaigns.get(campaign_id) is not None
    assert imports.get_contacts(unused_upload) is not None


def test_cleanup_deletes_old_unused_uploads():
    upload = import_service.save_import("u.csv", [Contact(name="A", phone="+1", valid=True)])

    assert demo_service.purge_old_data(now=_later(2)) == (0, 1)
    assert imports.get_contacts(upload) is None


def test_purge_loop_runs_at_once_and_stops(monkeypatch):
    ran = threading.Event()
    monkeypatch.setattr(demo_service, "purge_old_data", lambda: ran.set())

    loop = demo_service.PurgeLoop(interval_seconds=60)
    loop.start()
    assert ran.wait(timeout=5)
    loop.stop()

    assert not loop._thread.is_alive()


def test_purge_loop_survives_a_failed_pass(monkeypatch):
    calls: list[int] = []
    second_pass = threading.Event()

    def flaky() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database locked")
        second_pass.set()

    monkeypatch.setattr(demo_service, "purge_old_data", flaky)
    loop = demo_service.PurgeLoop(interval_seconds=0.01)
    loop.start()
    assert second_pass.wait(timeout=5)
    loop.stop()


class _FakeLoop:
    started = stopped = False

    def start(self) -> None:
        _FakeLoop.started = True

    def stop(self) -> None:
        _FakeLoop.stopped = True


@pytest.mark.parametrize(("mode", "runs"), [("demo", True), ("local", False)])
def test_the_cleanup_runs_only_in_demo_mode(monkeypatch, mode, runs):
    _FakeLoop.started = _FakeLoop.stopped = False
    monkeypatch.setattr("app.main.PurgeLoop", _FakeLoop)
    monkeypatch.setattr(settings, "app_mode", mode)

    with make_client():
        assert _FakeLoop.started is runs

    assert _FakeLoop.stopped is runs
