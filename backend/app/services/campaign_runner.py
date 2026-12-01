"""
Sends a campaign: works through its pending recipients one by one.

Each recipient is marked `sending` before the attempt and `sent` or
`failed` after it, each in its own committed write. If the server dies in
between, startup recovery turns `sending` into `unknown`, and those are
never resent automatically.
"""

import logging

from app.core.logging import mask_phone, redact
from app.db.repositories import recipients
from app.db.repositories.campaigns import CampaignState
from app.senders.base import FatalSendError, MessageSender, SendError
from app.services import campaign_service
from app.services.campaign_service import InvalidTransitionError

logger = logging.getLogger(__name__)


def run_campaign(campaign_id: str, sender: MessageSender) -> None:
    """
    Runs synchronously inside a FastAPI BackgroundTask, recording progress in
    the database so the frontend can poll GET /api/campaigns/{id}.

    `sender` is whichever `MessageSender` the app is configured with;
    this function never depends on a concrete implementation.

    Always leaves the campaign in a terminal state: "completed" if every
    pending recipient was attempted, "cancelled" if a cancel was requested,
    otherwise "failed" (fatal sender error or any unexpected exception).
    Recipients never reached stay "pending" and can be sent by resuming.
    """
    try:
        campaign_service.transition(campaign_id, "running", last_error=None)
    except InvalidTransitionError:
        # Cancelled (or otherwise moved on) before this task started.
        logger.info("Campaign %s was no longer pending; not sending", campaign_id)
        return

    final_status: CampaignState = "failed"
    last_error: str | None = None
    try:
        finished = _send_to_recipients(campaign_id, sender)
        final_status = "completed" if finished else "cancelled"
    except FatalSendError as exc:
        logger.warning("Campaign %s stopped: %s", campaign_id, redact(str(exc)))
        last_error = f"Campaign stopped: {exc}"
    except Exception:
        logger.exception("Campaign %s stopped by an unexpected error", campaign_id)
        last_error = "Campaign stopped by an unexpected error. See server logs."
    finally:
        campaign_service.clear_cancel_request(campaign_id)
        fields: dict[str, str | None] = {"current_contact": None}
        if last_error is not None:
            fields["last_error"] = last_error
        campaign_service.transition(campaign_id, final_status, **fields)


def _send_to_recipients(campaign_id: str, sender: MessageSender) -> bool:
    """Send each pending recipient its stored message, recording the outcome.

    Returns False if a cancel stopped it before every recipient was tried.
    Per-recipient `SendError`s are recorded and sending continues.
    `FatalSendError` (nothing was delivered) returns the recipient to
    `pending`; anything unexpected marks it `unknown`. Both propagate.
    """
    for recipient in recipients.list_for_campaign(campaign_id, status="pending"):
        if campaign_service.cancel_requested(campaign_id):
            return False
        campaign_service.update_progress(campaign_id, current_contact=recipient.name)
        recipients.set_status(recipient.id, "sending")
        try:
            confirmed = sender.send(recipient.phone, recipient.message)
        except FatalSendError:
            recipients.set_status(recipient.id, "pending")  # not delivered: can be resumed
            raise
        except SendError as exc:
            logger.warning(
                "Campaign %s: send to %s failed: %s",
                campaign_id,
                mask_phone(recipient.phone),
                redact(str(exc)),
            )
            recipients.set_status(recipient.id, "failed", str(exc))
            campaign_service.update_progress(campaign_id, last_error=f"{recipient.phone}: {exc}")
        except BaseException:
            # Unexpected: the message may or may not have gone out.
            recipients.set_status(recipient.id, "unknown", campaign_service.UNKNOWN_OUTCOME)
            raise
        else:
            recipients.set_status(recipient.id, "sent" if confirmed else "sent_unconfirmed")
    return True
