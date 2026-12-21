"""
Creates campaigns and sends them.

A campaign is stored with its template and one recipient row per valid
contact, each holding the exact message that preview showed. Sending works
through those rows, so what was previewed is what gets sent, and every
recipient's outcome is recorded.

Only one campaign may be pending or running at a time, because there is a
single WhatsApp browser session. Every status change goes through
`transition()`, which enforces `ALLOWED_TRANSITIONS`. Sending itself lives
in `campaign_runner`.
"""

import csv
import io
import logging
import threading
import uuid
from dataclasses import replace
from datetime import UTC, datetime, tzinfo

from app.core.config import settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.core.logging import mask_phone
from app.db.connection import transaction
from app.db.repositories import campaigns, recipients
from app.db.repositories.campaigns import CampaignRecord, CampaignState, CampaignWithCounts
from app.db.repositories.recipients import NewRecipient, RecipientRecord, RecipientState
from app.models.schemas import (
    MAX_CAMPAIGN_NAME_LENGTH,
    MAX_MESSAGE_LENGTH,
    CampaignStatus,
    Contact,
)
from app.senders.base import MessageSender
from app.services import import_service, template_service

logger = logging.getLogger(__name__)

# Makes "is a campaign active?" and "create/resume one" atomic within this
# process, and serialises status changes. Never held while sending.
_campaigns_lock = threading.RLock()

# Which status changes are allowed. Resuming moves a stopped campaign back
# to "pending", so the one-active-campaign rule still applies.
ALLOWED_TRANSITIONS: dict[CampaignState, frozenset[CampaignState]] = {
    "pending": frozenset({"running", "cancelled", "interrupted"}),
    "running": frozenset({"completed", "failed", "cancelled", "interrupted"}),
    "failed": frozenset({"pending"}),
    "cancelled": frozenset({"pending"}),
    "interrupted": frozenset({"pending", "cancelled"}),
    "completed": frozenset(),
}
RESUMABLE: frozenset[CampaignState] = frozenset({"failed", "cancelled", "interrupted"})

INTERRUPTED_MESSAGE = "Interrupted: the server stopped while this campaign was active."
UNKNOWN_OUTCOME = (
    "This send was interrupted, so it may have been delivered. It will not be resent automatically."
)

# Campaigns whose cancellation was requested while running; the runner
# checks this between sends.
_cancel_requested: set[str] = set()


class InvalidTransitionError(ConflictError):
    code = "invalid_campaign_transition"

    def __init__(self, current: str, requested: str) -> None:
        super().__init__(f"A {current} campaign can't be changed to {requested}.")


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

    _validate_template(template, template_service.available_fields(contacts))
    if not valid_contacts:
        raise InvalidInputError(
            "None of the uploaded contacts are valid, so there is nobody to send to.",
            code="no_valid_contacts",
        )
    people = _recipients_for(valid_contacts, template)
    too_long = sum(1 for p in people if len(p.message) > MAX_MESSAGE_LENGTH)
    if too_long:
        raise InvalidInputError(
            f"{too_long} message(s) would be longer than {MAX_MESSAGE_LENGTH:,} characters "
            "once filled in. Shorten the template or the values it uses.",
            code="message_too_long",
        )
    _ensure_connected(sender)
    return _insert_campaign(import_id, template, name, people)


def _ensure_connected(sender: MessageSender) -> None:
    if not sender.status().connected:
        raise ConflictError(
            "WhatsApp is not connected. Connect WhatsApp from the Dashboard, then try again.",
            code="whatsapp_not_connected",
        )


def default_campaign_name(created: datetime, tz: tzinfo | None = None) -> str:
    """ "Campaign Dec 18, 21:05", in this computer's time zone by default.

    BroadcastFlow runs on the user's own machine, so local server time is the
    user's time and matches the "Created" column the UI shows. `created_at`
    itself stays in UTC.
    """
    return f"Campaign {created.astimezone(tz):%b %d, %H:%M}"


def _insert_campaign(
    import_id: str | None, template: str, name: str | None, people: list[NewRecipient]
) -> CampaignStatus:
    """Store a pending campaign and its recipients, if no other campaign is active."""
    now = datetime.now(UTC)
    record = CampaignRecord(
        id=str(uuid.uuid4()),
        import_id=import_id,
        # A user-typed name is trimmed; a blank one gets the automatic name.
        name=(name or "").strip() or default_campaign_name(now),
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
            recipients.insert_many(record.id, people)
    return get_campaign(record.id)


def _recipients_for(contacts: list[Contact], template: str) -> list[NewRecipient]:
    """Snapshot each contact with its message already filled in."""
    return [
        NewRecipient(name=c.name, phone=c.phone, message=template_service.render_for(template, c))
        for c in contacts
    ]


def _validate_template(template: str, fields: list[str]) -> None:
    if not template.strip():
        raise InvalidInputError("Write a message template before sending.", code="empty_template")

    unknown = template_service.find_unknown_placeholders(template, set(fields))
    if unknown:
        used = ", ".join(f"{{{{{field}}}}}" for field in unknown)
        available = ", ".join(f"{{{{{field}}}}}" for field in fields)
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
    shown = [replace(r, phone=shown_phone(r.phone)) for r in page]
    return shown, recipients.count_for_campaign(campaign_id, status)


def shown_phone(phone: str) -> str:
    """A recipient's number as the UI and exports show it.

    The public demo is shared by every visitor, so there it is masked: one
    visitor must not be able to read numbers another visitor uploaded.
    """
    return mask_phone(phone) if settings.app_mode == "demo" else phone


def _to_status(found: CampaignWithCounts) -> CampaignStatus:
    c = found.campaign
    return CampaignStatus(
        id=c.id,
        name=c.name,
        status=c.status,
        total=found.total,
        sent=found.sent,
        failed=found.failed,
        unconfirmed=found.unconfirmed,
        current_contact=c.current_contact,
        created_at=c.created_at,
        last_error=c.last_error,
    )


def transition(campaign_id: str, to: CampaignState, **fields: str | None) -> None:
    """The only way a campaign's status changes (apart from startup recovery).

    Raises `NotFoundError` for an unknown campaign and `InvalidTransitionError`
    for a change `ALLOWED_TRANSITIONS` doesn't permit. Extra `fields`
    (current_contact, last_error) are written in the same update.
    """
    with _campaigns_lock:
        record = campaigns.get(campaign_id)
        if record is None:
            raise NotFoundError("Campaign not found.", code="campaign_not_found")
        if to not in ALLOWED_TRANSITIONS[record.status]:
            raise InvalidTransitionError(record.status, to)
        campaigns.update(campaign_id, status=to, **fields)
    logger.info("Campaign %s: %s -> %s", campaign_id, record.status, to)


def update_progress(campaign_id: str, **fields: str | None) -> None:
    """Record `current_contact` / `last_error` while sending (never the status)."""
    if "status" in fields:
        raise ValueError("Use transition() to change a campaign's status")
    campaigns.update(campaign_id, **fields)


def cancel_campaign(campaign_id: str) -> CampaignStatus:
    """Cancel a campaign. A running one stops before its next send."""
    with _campaigns_lock:
        status = get_campaign(campaign_id).status
        if status == "running":
            _cancel_requested.add(campaign_id)
        else:
            transition(campaign_id, "cancelled", current_contact=None)
    return get_campaign(campaign_id)


def cancel_requested(campaign_id: str) -> bool:
    return campaign_id in _cancel_requested


def clear_cancel_request(campaign_id: str) -> None:
    _cancel_requested.discard(campaign_id)


def resume_campaign(campaign_id: str, sender: MessageSender) -> CampaignStatus:
    """Make a stopped campaign pending again; only `pending` recipients get sent.

    Recipients already sent, failed or in an unknown state are never resent.
    """
    _ensure_connected(sender)
    with _campaigns_lock:
        current = get_campaign(campaign_id)
        if current.status not in RESUMABLE:
            raise InvalidTransitionError(current.status, "pending")
        if recipients.count_for_campaign(campaign_id, "pending") == 0:
            raise InvalidInputError(
                "Every recipient of this campaign has already been attempted.",
                code="nothing_to_resume",
            )
        if campaigns.has_active():
            raise CampaignAlreadyRunningError("resuming another one")
        transition(campaign_id, "pending", last_error=None)
    return get_campaign(campaign_id)


def retry_failed(campaign_id: str, sender: MessageSender) -> CampaignStatus:
    """Create a new campaign that resends to this campaign's failed recipients."""
    original = campaigns.get(campaign_id)
    if original is None:
        raise NotFoundError("Campaign not found.", code="campaign_not_found")
    failed = recipients.list_for_campaign(campaign_id, status="failed")
    if not failed:
        raise InvalidInputError(
            "This campaign has no failed recipients to retry.", code="no_failed_recipients"
        )
    _ensure_connected(sender)
    people = [NewRecipient(name=r.name, phone=r.phone, message=r.message) for r in failed]
    name = f"Retry: {original.name}"[:MAX_CAMPAIGN_NAME_LENGTH]
    return _insert_campaign(original.import_id, original.template, name, people)


def delete_finished_before(cutoff: datetime) -> int:
    """Delete campaigns created before `cutoff` that have stopped, with their
    recipients. Pending and running campaigns are never deleted."""
    with _campaigns_lock:  # so a campaign can't be resumed while it is deleted
        return campaigns.delete_finished_before(cutoff.isoformat(timespec="microseconds"))


def recover_interrupted_campaigns() -> int:
    """Startup: campaigns left pending/running by a stopped server become
    interrupted, and recipients caught mid-send become unknown."""
    with _campaigns_lock, transaction():
        count = campaigns.interrupt_active(INTERRUPTED_MESSAGE)
        recipients.mark_sending_unknown(UNKNOWN_OUTCOME)
    if count:
        logger.warning("Marked %d campaign(s) interrupted after a restart", count)
    return count


# Cells starting with these are run as formulas by spreadsheet apps.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: str | None) -> str:
    text = value or ""
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def export_csv(campaign_id: str) -> str:
    """Every recipient's outcome as CSV (name, phone, status, error)."""
    get_campaign(campaign_id)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["name", "phone", "status", "error"])
    for r in recipients.list_for_campaign(campaign_id):
        # The phone is a validated E.164 number; free text is neutralised.
        writer.writerow([_safe_cell(r.name), shown_phone(r.phone), r.status, _safe_cell(r.error)])
    return out.getvalue()
