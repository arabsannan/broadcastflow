"""Create, follow and manage campaigns and their recipients."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response

from app.api.dependencies import Sender, limit_campaign_starts
from app.models.schemas import (
    DEFAULT_RECIPIENTS_PAGE,
    MAX_RECIPIENTS_PAGE,
    CampaignCreateRequest,
    CampaignStatus,
    Recipient,
    RecipientPage,
    RecipientStatus,
)
from app.services import (
    campaign_runner,
    campaign_service,
)

router = APIRouter()


@router.post(
    "/campaigns", response_model=CampaignStatus, dependencies=[Depends(limit_campaign_starts)]
)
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


@router.post(
    "/campaigns/{campaign_id}/resume",
    response_model=CampaignStatus,
    dependencies=[Depends(limit_campaign_starts)],
)
def resume_campaign(
    campaign_id: str, background_tasks: BackgroundTasks, sender: Sender
) -> CampaignStatus:
    """Sends to the recipients that were never attempted. Nothing is resent."""
    campaign = campaign_service.resume_campaign(campaign_id, sender)
    background_tasks.add_task(campaign_runner.run_campaign, campaign.id, sender)
    return campaign


@router.post(
    "/campaigns/{campaign_id}/retry",
    response_model=CampaignStatus,
    dependencies=[Depends(limit_campaign_starts)],
)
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
