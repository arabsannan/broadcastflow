"""
HTTP layer. Routes stay thin on purpose — they parse the request,
call a service, and shape the response. No business logic lives here,
and no error translation either: services raise `app.core.errors`
exceptions, which `register_error_handlers` turns into responses.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Response, UploadFile

from app.core.config import settings
from app.core.errors import PayloadTooLargeError
from app.models.schemas import (
    DEFAULT_RECIPIENTS_PAGE,
    MAX_RECIPIENTS_PAGE,
    CampaignCreateRequest,
    CampaignStatus,
    PreviewItem,
    PreviewRequest,
    PreviewResponse,
    Recipient,
    RecipientPage,
    RecipientStatus,
    UploadResponse,
    WhatsAppStatus,
)
from app.senders import MessageSender, SenderStatus, get_sender
from app.services import (
    campaign_runner,
    campaign_service,
    contact_import_service,
    import_service,
    template_service,
)

router = APIRouter(prefix="/api")

# The process-wide sender; tests override `get_sender` via app.dependency_overrides.
Sender = Annotated[MessageSender, Depends(get_sender)]


def _read_upload(file: UploadFile) -> bytes:
    """Read the uploaded file, refusing anything over `settings.max_upload_bytes`.

    Starlette keeps at most 1 MB of an upload in memory and spools the rest
    to a temporary file; reading only `limit + 1` bytes from it means an
    oversized upload is never loaded into memory.
    """
    limit = settings.max_upload_bytes
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise PayloadTooLargeError(
            f"The file is too large. The maximum size is {limit / (1024 * 1024):g} MB.",
            code="file_too_large",
        )
    return data


# Plain `def`: parsing a spreadsheet is CPU-bound, so it runs in the threadpool
# instead of blocking the event loop.
@router.post("/upload", response_model=UploadResponse)
def upload_contacts(
    file: UploadFile,
    default_region: Annotated[str | None, Form(min_length=2, max_length=2)] = None,
) -> UploadResponse:
    """`default_region` (e.g. "GH") is used for numbers written without "+"."""
    file_bytes = _read_upload(file)
    contacts = contact_import_service.parse_contacts_file(
        file.filename or "", file_bytes, default_region
    )

    import_id = import_service.save_import(file.filename or "", contacts)
    valid_count = sum(1 for c in contacts if c.valid)

    return UploadResponse(
        import_id=import_id,
        fields=template_service.available_fields(contacts),
        total=len(contacts),
        valid_count=valid_count,
        invalid_count=len(contacts) - valid_count,
        contacts=contacts,
    )


@router.post("/preview", response_model=PreviewResponse)
def preview_template(payload: PreviewRequest) -> PreviewResponse:
    contacts = import_service.get_import_contacts(payload.import_id)

    valid_contacts = [c for c in contacts if c.valid]
    items = [
        PreviewItem(
            name=c.name,
            phone=c.phone,
            rendered_message=template_service.render_for(payload.template, c),
        )
        for c in valid_contacts[:5]  # preview the first 5 only
    ]
    unknown = template_service.find_unknown_placeholders(
        payload.template, set(template_service.available_fields(contacts))
    )
    missing = template_service.missing_value_counts(payload.template, valid_contacts)
    too_long = template_service.count_too_long(payload.template, valid_contacts)

    return PreviewResponse(
        items=items, unknown_placeholders=unknown, missing_values=missing, too_long=too_long
    )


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


@router.post("/campaigns", response_model=CampaignStatus)
def create_campaign(
    payload: CampaignCreateRequest, background_tasks: BackgroundTasks, sender: Sender
) -> CampaignStatus:
    campaign = campaign_service.create_campaign(
        payload.import_id, payload.template, sender, name=payload.name
    )
    background_tasks.add_task(campaign_runner.run_campaign, campaign.id, sender)
    return campaign


@router.post("/campaigns/{campaign_id}/cancel", response_model=CampaignStatus)
def cancel_campaign(campaign_id: str) -> CampaignStatus:
    """Cancels at once if not yet sending; a running campaign stops before its
    next send (poll GET /campaigns/{id} until the status is "cancelled")."""
    return campaign_service.cancel_campaign(campaign_id)


@router.post("/campaigns/{campaign_id}/resume", response_model=CampaignStatus)
def resume_campaign(
    campaign_id: str, background_tasks: BackgroundTasks, sender: Sender
) -> CampaignStatus:
    """Sends to the recipients that were never attempted. Nothing is resent."""
    campaign = campaign_service.resume_campaign(campaign_id, sender)
    background_tasks.add_task(campaign_runner.run_campaign, campaign.id, sender)
    return campaign


@router.post("/campaigns/{campaign_id}/retry", response_model=CampaignStatus)
def retry_failed_recipients(
    campaign_id: str, background_tasks: BackgroundTasks, sender: Sender
) -> CampaignStatus:
    """Creates and starts a new campaign for this campaign's failed recipients."""
    campaign = campaign_service.retry_failed(campaign_id, sender)
    background_tasks.add_task(campaign_runner.run_campaign, campaign.id, sender)
    return campaign


@router.get(
    "/campaigns/{campaign_id}/export.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def export_campaign(campaign_id: str) -> Response:
    return Response(
        content=campaign_service.export_csv(campaign_id),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="campaign-{campaign_id}.csv"'},
    )


# Campaign reads query the database, so they are plain `def` (threadpool).
@router.get("/campaigns", response_model=list[CampaignStatus])
def get_campaigns() -> list[CampaignStatus]:
    return campaign_service.list_campaigns()


@router.get("/campaigns/{campaign_id}", response_model=CampaignStatus)
def get_campaign(campaign_id: str) -> CampaignStatus:
    return campaign_service.get_campaign(campaign_id)


@router.get("/campaigns/{campaign_id}/recipients", response_model=RecipientPage)
def get_campaign_recipients(
    campaign_id: str,
    status: RecipientStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_RECIPIENTS_PAGE)] = DEFAULT_RECIPIENTS_PAGE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RecipientPage:
    page, total = campaign_service.list_recipients(campaign_id, status, limit, offset)
    return RecipientPage(
        items=[Recipient(name=r.name, phone=r.phone, status=r.status, error=r.error) for r in page],
        total=total,
        limit=limit,
        offset=offset,
    )
