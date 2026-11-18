"""
Orchestrates the CSV -> template -> send flow and tracks progress.

Storage is a plain in-memory dict, on purpose: this app has no
authentication and no persistence requirement, so a database, Redis, or
task queue would be complexity with no payoff for the timeline. If this
ever needs to survive a server restart or run for multiple users at
once, that's the natural next upgrade — noted in the README instead of
built preemptively.
"""

import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models.schemas import Contact, CampaignStatus
from app.senders.base import FatalSendError, MessageSender, SendError
from app.services import template_service

logger = logging.getLogger(__name__)

# session_id -> list[Contact]   (uploaded, not yet sent)
_sessions: dict[str, list[Contact]] = {}

# campaign_id -> CampaignStatus  (created / running / completed campaigns)
_campaigns: dict[str, CampaignStatus] = {}

# Guards campaign status transitions, so "is a campaign active?" and
# "create a new one" happen atomically. Never held while sending.
_campaigns_lock = threading.Lock()

ACTIVE_STATUSES = frozenset({"pending", "running"})


class CampaignAlreadyRunningError(ConflictError):
    """A campaign is already pending or running; only one may run at a time
    because there is a single WhatsApp browser session."""

    code = "campaign_in_progress"

    def __init__(self, action: str) -> None:
        super().__init__(f"A campaign is still sending. Wait for it to finish before {action}.")


def store_session(contacts: list[Contact]) -> str:
    session_id = str(uuid.uuid4())
    _sessions[session_id] = contacts
    return session_id


def get_session_contacts(session_id: str) -> list[Contact]:
    if session_id not in _sessions:
        raise NotFoundError(
            "Unknown upload. Please upload your contacts again.", code="upload_not_found"
        )
    return _sessions[session_id]


def has_active_campaign() -> bool:
    """True while any campaign is pending or running."""
    with _campaigns_lock:
        return _has_active_campaign_locked()


def ensure_no_active_campaign(action: str) -> None:
    """Raise `CampaignAlreadyRunningError` if a campaign is pending or running.

    `action` completes the user-facing sentence, e.g. "disconnecting".
    """
    if has_active_campaign():
        raise CampaignAlreadyRunningError(action)


def _has_active_campaign_locked() -> bool:
    return any(c.status in ACTIVE_STATUSES for c in _campaigns.values())


def create_campaign(
    session_id: str, template: str, sender: MessageSender, name: Optional[str] = None
) -> CampaignStatus:
    """Create a pending campaign, after checking it can actually be sent.

    Nothing is created if any check fails:
    - `NotFoundError` (upload_not_found): unknown upload.
    - `InvalidInputError`: empty_template, unknown_placeholders, no_valid_contacts.
    - `ConflictError`: whatsapp_not_connected, or `CampaignAlreadyRunningError`.
    """
    contacts = get_session_contacts(session_id)
    valid_contacts = [c for c in contacts if c.valid]

    _validate_template(template)
    if not valid_contacts:
        raise InvalidInputError(
            "None of the uploaded contacts are valid, so there is nobody to send to.",
            code="no_valid_contacts",
        )
    if not sender.status().connected:
        raise ConflictError(
            "WhatsApp is not connected. Connect WhatsApp from the Dashboard, then try again.",
            code="whatsapp_not_connected",
        )

    with _campaigns_lock:
        if _has_active_campaign_locked():
            raise CampaignAlreadyRunningError("starting a new one")

        campaign_id = str(uuid.uuid4())
        status = CampaignStatus(
            id=campaign_id,
            name=name or f"Campaign {datetime.now(timezone.utc).strftime('%b %d, %H:%M')}",
            status="pending",
            total=len(valid_contacts),
            sent=0,
            failed=0,
            current_contact=None,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        _campaigns[campaign_id] = status
    return status


def _validate_template(template: str) -> None:
    if not template.strip():
        raise InvalidInputError(
            "Write a message template before sending.", code="empty_template"
        )

    unknown = template_service.find_unknown_placeholders(
        template, template_service.CONTACT_FIELDS
    )
    if unknown:
        used = ", ".join(f"{{{{{field}}}}}" for field in unknown)
        available = ", ".join(f"{{{{{field}}}}}" for field in sorted(template_service.CONTACT_FIELDS))
        raise InvalidInputError(
            f"Your template uses fields your contacts don't have: {used}. "
            f"Available fields: {available}.",
            code="unknown_placeholders",
        )


def get_campaign(campaign_id: str) -> CampaignStatus:
    if campaign_id not in _campaigns:
        raise NotFoundError("Campaign not found.", code="campaign_not_found")
    return _campaigns[campaign_id]


def list_campaigns() -> list[CampaignStatus]:
    with _campaigns_lock:
        campaigns = list(_campaigns.values())
    return sorted(campaigns, key=lambda c: c.created_at, reverse=True)


def run_campaign(
    campaign_id: str, session_id: str, template: str, sender: MessageSender
) -> None:
    """
    Runs synchronously inside a FastAPI BackgroundTask. Updates the
    shared `_campaigns[campaign_id]` object as it goes, so the frontend
    can poll GET /api/campaigns/{id} for live progress.

    `sender` is whichever `MessageSender` the app is configured with;
    this function never depends on a concrete implementation.

    Always leaves the campaign in a terminal state: "completed" if every
    contact was attempted, otherwise "failed" (fatal sender error or any
    unexpected exception). `failed` counts only contacts that were
    attempted and failed; contacts never reached are neither sent nor failed.
    """
    with _campaigns_lock:
        campaign = _campaigns[campaign_id]
        campaign.status = "running"

    final_status = "failed"
    try:
        _send_to_contacts(campaign, session_id, template, sender)
        final_status = "completed"
    except FatalSendError as exc:
        campaign.last_error = f"Campaign stopped: {exc}"
    except Exception:
        logger.exception("Campaign %s stopped by an unexpected error", campaign_id)
        campaign.last_error = "Campaign stopped by an unexpected error. See server logs."
    finally:
        with _campaigns_lock:
            campaign.status = final_status
            campaign.current_contact = None


def _send_to_contacts(
    campaign: CampaignStatus, session_id: str, template: str, sender: MessageSender
) -> None:
    """Send to every valid contact, recording each per-contact outcome.

    Per-contact `SendError`s are counted and sending continues;
    `FatalSendError` and anything unexpected propagate to the caller.
    """
    contacts = [c for c in get_session_contacts(session_id) if c.valid]

    for contact in contacts:
        campaign.current_contact = contact.name
        message = template_service.render(template, {"name": contact.name, "phone": contact.phone})
        try:
            sender.send(contact.phone, message)
        except FatalSendError:
            raise
        except SendError as exc:
            campaign.failed += 1
            campaign.last_error = f"{contact.phone}: {exc}"
        else:
            campaign.sent += 1