"""
HTTP layer. Routes stay thin on purpose — they parse the request,
call a service, and shape the response. No business logic lives here.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile

from app.models.schemas import (
    CampaignCreateRequest,
    CampaignStatus,
    PreviewRequest,
    PreviewResponse,
    PreviewItem,
    UploadResponse,
    WhatsAppStatus,
)
from app.senders import MessageSender, SenderStatus, get_sender
from app.services import campaign_service, template_service, contact_import_service

router = APIRouter(prefix="/api")

# The process-wide sender; tests override `get_sender` via app.dependency_overrides.
Sender = Annotated[MessageSender, Depends(get_sender)]


@router.post("/upload", response_model=UploadResponse)
async def upload_contacts(file: UploadFile) -> UploadResponse:
    file_bytes = await file.read()
    try:
        contacts = contact_import_service.parse_contacts_file(file.filename, file_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session_id = campaign_service.store_session(contacts)
    valid_count = sum(1 for c in contacts if c.valid)

    return UploadResponse(
        session_id=session_id,
        total=len(contacts),
        valid_count=valid_count,
        invalid_count=len(contacts) - valid_count,
        contacts=contacts,
    )


@router.post("/preview", response_model=PreviewResponse)
async def preview_template(payload: PreviewRequest) -> PreviewResponse:
    try:
        contacts = campaign_service.get_session_contacts(payload.session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    valid_contacts = [c for c in contacts if c.valid][:5]  # preview first 5 only
    items = [
        PreviewItem(
            name=c.name,
            phone=c.phone,
            rendered_message=template_service.render(
                payload.template, {"name": c.name, "phone": c.phone}
            ),
        )
        for c in valid_contacts
    ]
    unknown = template_service.find_unknown_placeholders(payload.template, {"name", "phone"})

    return PreviewResponse(items=items, unknown_placeholders=unknown)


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
    if campaign_service.has_active_campaign():
        raise HTTPException(
            status_code=409,
            detail="A campaign is still sending. Wait for it to finish before disconnecting.",
        )
    sender.disconnect()
    return _to_response(sender.status())


@router.post("/campaigns", response_model=CampaignStatus)
async def create_campaign(
    payload: CampaignCreateRequest, background_tasks: BackgroundTasks, sender: Sender
) -> CampaignStatus:
    try:
        campaign = campaign_service.create_campaign(payload.session_id, payload.name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except campaign_service.CampaignAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    background_tasks.add_task(
        campaign_service.run_campaign, campaign.id, payload.session_id, payload.template, sender
    )
    return campaign


@router.get("/campaigns", response_model=list[CampaignStatus])
async def get_campaigns() -> list[CampaignStatus]:
    return campaign_service.list_campaigns()


@router.get("/campaigns/{campaign_id}", response_model=CampaignStatus)
async def get_campaign(campaign_id: str) -> CampaignStatus:
    try:
        return campaign_service.get_campaign(campaign_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
