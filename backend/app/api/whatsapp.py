"""Connect, check and disconnect the WhatsApp session."""

from fastapi import APIRouter

from app.api.dependencies import Sender
from app.models.schemas import (
    WhatsAppStatus,
)
from app.senders import SenderStatus
from app.services import (
    campaign_service,
)

router = APIRouter()


# The WhatsApp routes are plain `def` so FastAPI runs them in its threadpool:
# they may make short calls to the browser and must never block the event loop.


def _to_response(status: SenderStatus) -> WhatsAppStatus:
    return WhatsAppStatus(state=status.state, connected=status.connected, message=status.message)


@router.post("/whatsapp/connect", response_model=WhatsAppStatus, status_code=202)
def connect_whatsapp(sender: Sender) -> WhatsAppStatus:
    """Starts opening WhatsApp Web in the background and returns at once.
    Poll GET /whatsapp/status for progress (e.g. waiting for the QR scan)."""
    sender.connect()
    return _to_response(sender.status())


@router.get("/whatsapp/status", response_model=WhatsAppStatus)
def whatsapp_status(sender: Sender) -> WhatsAppStatus:
    return _to_response(sender.status())


@router.post("/whatsapp/disconnect", response_model=WhatsAppStatus)
def disconnect_whatsapp(sender: Sender) -> WhatsAppStatus:
    campaign_service.ensure_no_active_campaign("disconnecting")
    sender.disconnect()
    return _to_response(sender.status())
