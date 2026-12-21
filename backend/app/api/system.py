"""Service-level endpoints."""

from fastapi import APIRouter

from app.core.config import settings
from app.models.schemas import (
    MAX_CAMPAIGN_NAME_LENGTH,
    MAX_MESSAGE_LENGTH,
    MAX_TEMPLATE_LENGTH,
    AppConfig,
)

router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/config", response_model=AppConfig)
def get_config() -> AppConfig:
    """What the UI needs to know about this server, e.g. to estimate sending time."""
    return AppConfig(
        mode=settings.app_mode,
        sender=settings.sender,
        message_delay_seconds=settings.message_delay_seconds,
        max_template_length=MAX_TEMPLATE_LENGTH,
        max_campaign_name_length=MAX_CAMPAIGN_NAME_LENGTH,
        max_message_length=MAX_MESSAGE_LENGTH,
        max_upload_bytes=settings.max_upload_bytes,
        max_contacts=settings.max_contacts,
    )
