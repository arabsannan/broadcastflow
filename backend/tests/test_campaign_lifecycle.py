"""C4: status rules, cancel, crash recovery, resume, retry and export."""

import csv
import io
import itertools
import threading

import pytest

from app.core.errors import ConflictError, InvalidInputError
from app.db.repositories import campaigns, recipients
from app.models.schemas import Contact
from app.senders import FatalSendError, SendError
from app.services import campaign_runner, campaign_service, import_service
from app.services.campaign_service import (
    ALLOWED_TRANSITIONS,
    UNKNOWN_OUTCOME,
    CampaignAlreadyRunningError,
    InvalidTransitionError,
)
from tests.helpers import connected_sender, make_client
from tests.test_campaign_flow import RecordingSender

PEOPLE = [("Ama", "+233241234567"), ("Kofi", "+233201234567"), ("Esi", "+233241234568")]
AMA, KOFI, ESI = (phone for _, phone in PEOPLE)
STATES = list(ALLOWED_TRANSITIONS)


def _campaign(name: str = "Launch") -> str:
    contacts = [Contact(name=n, phone=p, valid=True) for n, p in PEOPLE]
    import_id = import_service.save_import("c.csv", contacts)
    return campaign_service.create_campaign(
        import_id, "Hi {{name}}", connected_sender(), name=name
    ).id


def _statuses(campaign_id: str) -> dict[str, str]:
    return {r.phone: r.status for r in recipients.list_for_campaign(campaign_id)}


def _force_status(campaign_id: str, status: str) -> None:
    campaigns.update(campaign_id, status=status)


class CallbackSender(RecordingSender):
    """Runs `on_send(phone)` during each send, before recording it."""

    def __init__(self, on_send, errors=None) -> None:
        super().__init__(errors)
        self.on_send = on_send

    def send(self, phone: str, message: str) -> bool:
        self.on_send(phone)
        return super().send(phone, message)


# --- status rules ----------------------------------------------------------------


@pytest.mark.parametrize(("current", "requested"), list(itertools.product(STATES, STATES)))
def test_transition_table_is_enforced(current, requested):
    campaign_id = _campaign()
    _force_status(campaign_id, current)

    if requested in ALLOWED_TRANSITIONS[current]:
        campaign_service.transition(campaign_id, requested)
        assert campaign_service.get_campaign(campaign_id).status == requested
    else:
        with pytest.raises(InvalidTransitionError):
            campaign_service.transition(campaign_id, requested)
        assert campaign_service.get_campaign(campaign_id).status == current


def test_completed_is_final():
    assert ALLOWED_TRANSITIONS["completed"] == frozenset()


def test_progress_updates_cannot_change_status():
    with pytest.raises(ValueError):
        campaign_service.update_progress(_campaign(), status="completed")


# --- mark before sending -------------------------------------------------------


def test_recipient_is_marked_sending_during_the_attempt():
    campaign_id = _campaign()
    seen: list[str] = []
    sender = CallbackSender(lambda phone: seen.append(_statuses(campaign_id)[phone]))

    campaign_runner.run_campaign(campaign_id, sender)

    assert seen == ["sending", "sending", "sending"]
    assert set(_statuses(campaign_id).values()) == {"sent"}


# --- cancel ------------------------------------------------------------------------


def test_cancelling_a_pending_campaign_is_immediate_and_nothing_is_sent():
    campaign_id = _campaign()

    assert campaign_service.cancel_campaign(campaign_id).status == "cancelled"
    sender = RecordingSender()
    campaign_runner.run_campaign(campaign_id, sender)  # the queued task arrives late

    assert sender.attempted == []
    assert campaign_service.get_campaign(campaign_id).status == "cancelled"


def test_cancel_stops_a_running_campaign_within_one_send():
    campaign_id = _campaign()

    def cancel_during_first_send(phone: str) -> None:
        if phone == AMA:
            assert campaign_service.cancel_campaign(campaign_id).status == "running"

    sender = CallbackSender(cancel_during_first_send)
    campaign_runner.run_campaign(campaign_id, sender)

    assert sender.attempted == [AMA]
    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.current_contact) == ("cancelled", 1, None)
    assert _statuses(campaign_id) == {AMA: "sent", KOFI: "pending", ESI: "pending"}
    assert not campaign_service.cancel_requested(campaign_id)


def test_cancelling_a_finished_campaign_is_refused():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender())

    with pytest.raises(InvalidTransitionError):
        campaign_service.cancel_campaign(campaign_id)


# --- failures and crash recovery -----------------------------------------------


def test_fatal_error_returns_the_recipient_to_pending():
    campaign_id = _campaign()

    campaign_runner.run_campaign(campaign_id, RecordingSender({KOFI: FatalSendError("closed")}))

    assert campaign_service.get_campaign(campaign_id).status == "failed"
    assert _statuses(campaign_id) == {AMA: "sent", KOFI: "pending", ESI: "pending"}


def test_unexpected_error_marks_the_recipient_unknown():
    campaign_id = _campaign()

    campaign_runner.run_campaign(campaign_id, RecordingSender({KOFI: RuntimeError("bug")}))

    (kofi,) = recipients.list_for_campaign(campaign_id, status="unknown")
    assert (kofi.phone, kofi.error) == (KOFI, UNKNOWN_OUTCOME)


def _simulate_crash_mid_send(campaign_id: str) -> None:
    """The state a killed server leaves: running, one sent, one mid-send."""
    campaign_service.transition(campaign_id, "running")
    first, second, _ = recipients.list_for_campaign(campaign_id)
    recipients.set_status(first.id, "sent")
    recipients.set_status(second.id, "sending")


def test_restart_marks_running_campaign_interrupted_and_mid_send_unknown():
    campaign_id = _campaign()
    _simulate_crash_mid_send(campaign_id)

    with make_client():  # app startup runs recovery
        pass

    campaign = campaign_service.get_campaign(campaign_id)
    assert campaign.status == "interrupted"
    assert campaign.last_error == campaign_service.INTERRUPTED_MESSAGE
    assert _statuses(campaign_id) == {AMA: "sent", KOFI: "unknown", ESI: "pending"}


def test_restart_also_releases_a_campaign_that_never_started():
    campaign_id = _campaign()

    assert campaign_service.recover_interrupted_campaigns() == 1

    assert campaign_service.get_campaign(campaign_id).status == "interrupted"
    assert not campaign_service.has_active_campaign()


def test_recovery_with_nothing_active_changes_nothing():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender())

    assert campaign_service.recover_interrupted_campaigns() == 0
    assert campaign_service.get_campaign(campaign_id).status == "completed"


# --- resume ----------------------------------------------------------------------


def test_resume_never_resends_sent_or_unknown_recipients():
    campaign_id = _campaign()
    _simulate_crash_mid_send(campaign_id)
    campaign_service.recover_interrupted_campaigns()

    assert campaign_service.resume_campaign(campaign_id, connected_sender()).status == "pending"
    sender = RecordingSender()
    campaign_runner.run_campaign(campaign_id, sender)

    assert sender.attempted == [ESI]
    assert campaign_service.get_campaign(campaign_id).status == "completed"
    assert _statuses(campaign_id) == {AMA: "sent", KOFI: "unknown", ESI: "sent"}


def test_resume_after_a_fatal_error_sends_the_rest():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender({KOFI: FatalSendError("closed")}))

    campaign_service.resume_campaign(campaign_id, connected_sender())
    sender = RecordingSender()
    campaign_runner.run_campaign(campaign_id, sender)

    assert sender.attempted == [KOFI, ESI]
    campaign = campaign_service.get_campaign(campaign_id)
    assert (campaign.status, campaign.sent, campaign.last_error) == ("completed", 3, None)


def test_resume_is_refused_for_a_completed_campaign():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender())

    with pytest.raises(InvalidTransitionError):
        campaign_service.resume_campaign(campaign_id, connected_sender())


def test_resume_is_refused_when_nobody_is_left():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender({ESI: FatalSendError("closed")}))
    (esi,) = recipients.list_for_campaign(campaign_id, status="pending")
    recipients.set_status(esi.id, "failed", "gave up")

    with pytest.raises(InvalidInputError) as exc_info:
        campaign_service.resume_campaign(campaign_id, connected_sender())
    assert exc_info.value.code == "nothing_to_resume"


def test_resume_is_refused_while_another_campaign_is_active():
    stopped = _campaign("Stopped")
    campaign_service.cancel_campaign(stopped)
    _campaign("Active")

    with pytest.raises(CampaignAlreadyRunningError):
        campaign_service.resume_campaign(stopped, connected_sender())
    assert campaign_service.get_campaign(stopped).status == "cancelled"


def test_resume_needs_whatsapp_connected():
    campaign_id = _campaign()
    campaign_service.cancel_campaign(campaign_id)
    disconnected = connected_sender()
    disconnected.disconnect()

    with pytest.raises(ConflictError) as exc_info:
        campaign_service.resume_campaign(campaign_id, disconnected)
    assert exc_info.value.code == "whatsapp_not_connected"


# --- retry ------------------------------------------------------------------------


def test_retry_creates_a_new_campaign_for_failed_recipients_only():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender({KOFI: SendError("busy")}))

    retry = campaign_service.retry_failed(campaign_id, connected_sender())
    sender = RecordingSender()
    campaign_runner.run_campaign(retry.id, sender)

    assert retry.id != campaign_id
    assert (retry.name, retry.total) == ("Retry: Launch", 1)
    assert sender.sent == [(KOFI, "Hi Kofi")]
    original = campaign_service.get_campaign(campaign_id)
    assert (original.sent, original.failed) == (2, 1)  # the original is unchanged


def test_retry_is_refused_while_another_campaign_is_active():
    campaign_id = _campaign()
    campaign_runner.run_campaign(campaign_id, RecordingSender({KOFI: SendError("busy")}))
    _campaign("Active")

    with pytest.raises(CampaignAlreadyRunningError):
        campaign_service.retry_failed(campaign_id, connected_sender())


# --- API -------------------------------------------------------------------------


def test_cancel_resume_and_retry_through_the_api(client, dry_run_sender):
    client.post("/api/whatsapp/connect")
    campaign_id = _campaign()

    cancelled = client.post(f"/api/campaigns/{campaign_id}/cancel").json()
    resumed = client.post(f"/api/campaigns/{campaign_id}/resume").json()
    finished = client.get(f"/api/campaigns/{campaign_id}").json()

    assert cancelled["status"] == "cancelled"
    assert resumed["status"] == "pending"
    assert (finished["status"], finished["sent"]) == ("completed", 3)


def test_resume_twice_is_refused(client):
    client.post("/api/whatsapp/connect")
    campaign_id = _campaign()
    client.post(f"/api/campaigns/{campaign_id}/cancel")
    client.post(f"/api/campaigns/{campaign_id}/resume")  # runs to completion

    response = client.post(f"/api/campaigns/{campaign_id}/resume")

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_campaign_transition"


def test_export_csv_lists_every_outcome_and_neutralises_formulas(client):
    contacts = [
        Contact(name='=HYPERLINK("http://evil")', phone=AMA, valid=True),
        Contact(name="Kofi", phone=KOFI, valid=True),
    ]
    import_id = import_service.save_import("c.csv", contacts)
    campaign_id = campaign_service.create_campaign(import_id, "Hi", connected_sender()).id
    campaign_runner.run_campaign(campaign_id, RecordingSender({KOFI: SendError("-1 not found")}))

    response = client.get(f"/api/campaigns/{campaign_id}/export.csv")

    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="campaign-{campaign_id}.csv"'
    )
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows == [
        ["name", "phone", "status", "error"],
        ['\'=HYPERLINK("http://evil")', AMA, "sent", ""],
        ["Kofi", KOFI, "failed", "'-1 not found"],
    ]


def test_campaign_status_values_are_all_known(client):
    campaign_id = _campaign()
    campaign_service.cancel_campaign(campaign_id)

    status = client.get(f"/api/campaigns/{campaign_id}").json()["status"]

    assert status in ALLOWED_TRANSITIONS


# --- E3: cancel from another thread while a send is in progress ------------------


class BlockingSender(RecordingSender):
    """The first send blocks until released, so another thread can act mid-send."""

    def __init__(self) -> None:
        super().__init__()
        self.sending = threading.Event()
        self.release = threading.Event()

    def send(self, phone: str, message: str) -> bool:
        if not self.attempted:
            self.sending.set()
            assert self.release.wait(timeout=5)
        return super().send(phone, message)


def test_cancel_from_another_thread_stops_the_runner_after_the_current_send():
    campaign_id = _campaign()
    sender = BlockingSender()
    runner = threading.Thread(target=campaign_runner.run_campaign, args=(campaign_id, sender))
    runner.start()

    assert sender.sending.wait(timeout=5)  # the runner is inside send() for Ama
    assert campaign_service.cancel_campaign(campaign_id).status == "running"
    sender.release.set()
    runner.join(timeout=5)

    assert not runner.is_alive()
    assert sender.attempted == [AMA]
    assert campaign_service.get_campaign(campaign_id).status == "cancelled"
    assert _statuses(campaign_id) == {AMA: "sent", KOFI: "pending", ESI: "pending"}
