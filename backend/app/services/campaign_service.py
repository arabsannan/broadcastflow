"""
Creates campaigns and sends them.

A campaign is stored with its template and one recipient row per valid
contact, each holding the exact message that preview showed. Sending works
through those rows, so what was previewed is what gets sent, and every
recipient's outcome is recorded.

Only one campaign may be pending or running at a time, because there is a
single WhatsApp browser session.
"""

import logging
import threading
import uuid
from datetime import UTC, datetime

from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.connection import transaction
from app.db.repositories import campaigns, recipients
from app.db.repositories.campaigns import CampaignRecord, CampaignWithCounts
from app.db.repositories.recipients import NewRecipient, RecipientRecord, RecipientState
from app.models.schemas import CampaignStatus, Contact
from app.senders.base import FatalSendError, MessageSender, SendError
from app.services import import_service, template_service

logger = logging.getLogger(__name__)

# Makes "is a campaign active?" and "create a new one" atomic within this
# process. Never held while sending.
_campaigns_lock = threading.Lock()


class CampaignAlreadyRunningError(ConflictError):
    """A campaign is already pending or running; only one may run at a time
    because there is a single WhatsApp browser session."""

    code = "campaign_in_progress"

    def __init__(self, action: str) -> None:
        super().__init__(f"A campaign is still sending. Wait for it to finish before {action}.")


def has_active_campaign() -> bool:
    """True while any campaign is pending or running."""
    return campaigns.has_active()


def ensure_no_active_campaign(action: str) -> None:
    """Raise `CampaignAlreadyRunningError` if a campaign is pending or running.

    `action` completes the user-facing sentence, e.g. "disconnecting".
    """
    if has_active_campaign():
        raise CampaignAlreadyRunningError(action)


def create_campaign(
    import_id: str, template: str, sender: MessageSender, name: str | None = None
) -> CampaignStatus:
    """Create a pending campaign, after checking it can actually be sent.

    Nothing is created if any check fails:
    - `NotFoundError` (upload_not_found): unknown upload.
    - `InvalidInputError`: empty_template, unknown_placeholders, no_valid_contacts.
    - `ConflictError`: whatsapp_not_connected, or `CampaignAlreadyRunningError`.
    """
    contacts = import_service.get_import_contacts(import_id)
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

    now = datetime.now(UTC)
    record = CampaignRecord(
        id=str(uuid.uuid4()),
        import_id=import_id,
        name=name or f"Campaign {now.strftime('%b %d, %H:%M')}",
        template=template,
        status="pending",
        current_contact=None,
        last_error=None,
        created_at=now.isoformat(timespec="microseconds"),
    )
    with _campaigns_lock:
        if campaigns.has_active():
            raise CampaignAlreadyRunningError("starting a new one")
        with transaction():
            campaigns.insert(record)
            recipients.insert_many(record.id, _recipients_for(valid_contacts, template))
    return get_campaign(record.id)


def _recipients_for(contacts: list[Contact], template: str) -> list[NewRecipient]:
    """Snapshot each contact with its message already filled in."""
    return [
        NewRecipient(
            name=c.name,
            phone=c.phone,
            message=template_service.render(template, {"name": c.name, "phone": c.phone}),
        )
        for c in contacts
    ]


def _validate_template(template: str) -> None:
    if not template.strip():
        raise InvalidInputError("Write a message template before sending.", code="empty_template")

    unknown = template_service.find_unknown_placeholders(template, template_service.CONTACT_FIELDS)
    if unknown:
        used = ", ".join(f"{{{{{field}}}}}" for field in unknown)
        available = ", ".join(
            f"{{{{{field}}}}}" for field in sorted(template_service.CONTACT_FIELDS)
        )
        raise InvalidInputError(
            f"Your template uses fields your contacts don't have: {used}. "
            f"Available fields: {available}.",
            code="unknown_placeholders",
        )


def get_campaign(campaign_id: str) -> CampaignStatus:
    found = campaigns.get_with_counts(campaign_id)
    if found is None:
        raise NotFoundError("Campaign not found.", code="campaign_not_found")
    return _to_status(found)


def list_campaigns() -> list[CampaignStatus]:
    """Newest first; one database query however many campaigns exist."""
    return [_to_status(found) for found in campaigns.list_with_counts()]


def list_recipients(
    campaign_id: str, status: RecipientState | None, limit: int, offset: int
) -> tuple[list[RecipientRecord], int]:
    """One page of a campaign's recipients, plus how many match in total."""
    get_campaign(campaign_id)  # 404 for an unknown campaign
    page = recipients.list_for_campaign(campaign_id, status=status, limit=limit, offset=offset)
    return page, recipients.count_for_campaign(campaign_id, status)


def _to_status(found: CampaignWithCounts) -> CampaignStatus:
    c = found.campaign
    return CampaignStatus(
        id=c.id,
        name=c.name,
        status=c.status,
        total=found.total,
        sent=found.sent,
        failed=found.failed,
        current_contact=c.current_contact,
        created_at=c.created_at,
        last_error=c.last_error,
    )


def run_campaign(campaign_id: str, sender: MessageSender) -> None:
    """
    Runs synchronously inside a FastAPI BackgroundTask, recording progress in
    the database so the frontend can poll GET /api/campaigns/{id}.

    `sender` is whichever `MessageSender` the app is configured with;
    this function never depends on a concrete implementation.

    Always leaves the campaign in a terminal state: "completed" if every
    recipient was attempted, otherwise "failed" (fatal sender error or any
    unexpected exception). Recipients never reached stay "pending": they are
    neither sent nor failed.
    """
    with _campaigns_lock:
        campaigns.update(campaign_id, status="running")

    final_status = "failed"
    last_error: str | None = None
    try:
        _send_to_recipients(campaign_id, sender)
        final_status = "completed"
    except FatalSendError as exc:
        last_error = f"Campaign stopped: {exc}"
    except Exception:
        logger.exception("Campaign %s stopped by an unexpected error", campaign_id)
        last_error = "Campaign stopped by an unexpected error. See server logs."
    finally:
        fields: dict[str, str | None] = {"status": final_status, "current_contact": None}
        if last_error is not None:
            fields["last_error"] = last_error
        with _campaigns_lock:
            campaigns.update(campaign_id, **fields)


def _send_to_recipients(campaign_id: str, sender: MessageSender) -> None:
    """Send each pending recipient its stored message, recording the outcome.

    Per-recipient `SendError`s are recorded and sending continues;
    `FatalSendError` and anything unexpected propagate to the caller.
    """
    for recipient in recipients.list_for_campaign(campaign_id, status="pending"):
        campaigns.update(campaign_id, current_contact=recipient.name)
        try:
            sender.send(recipient.phone, recipient.message)
        except FatalSendError:
            raise
        except SendError as exc:
            recipients.set_status(recipient.id, "failed", str(exc))
            campaigns.update(campaign_id, last_error=f"{recipient.phone}: {exc}")
        else:
            recipients.set_status(recipient.id, "sent")
