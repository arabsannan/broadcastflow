"""
Request/response shapes for the API.

Keeping these separate from the service logic means the frontend
contract (what JSON looks like) can be reviewed in one place, without
wading through business logic. The frontend's TypeScript types are
generated from these (backend/scripts/generate_ts_types.py); never edit
them by hand.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

# Request size limits (oversized values are rejected with 422 validation_error).
MAX_TEMPLATE_LENGTH = 4096  # frontend/src/components/TemplateEditor.tsx mirrors this
# Longest filled-in message a campaign may send. Long messages make long
# deep-link URLs; this is a conservative limit pending a live check (C11).
MAX_MESSAGE_LENGTH = 4096
MAX_CAMPAIGN_NAME_LENGTH = 100
DEFAULT_RECIPIENTS_PAGE = 100
MAX_RECIPIENTS_PAGE = 500

UploadId = Annotated[str, Field(min_length=1, max_length=64)]
Template = Annotated[str, Field(max_length=MAX_TEMPLATE_LENGTH)]
Count = Annotated[int, Field(ge=0)]


class ApiModel(BaseModel):
    # A response field with a default is still always present, so the
    # schema (and the generated TypeScript) marks it required.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class Contact(ApiModel):
    name: str
    phone: str
    valid: bool
    error: str | None = None
    # Values of the file's other columns, keyed by normalised field name.
    fields: dict[str, str] = Field(default_factory=dict)


class UploadResponse(ApiModel):
    import_id: str
    fields: list[str]  # every merge field the template can use, in column order
    total: Count
    valid_count: Count
    invalid_count: Count
    contacts: list[Contact]


class PreviewRequest(ApiModel):
    import_id: UploadId
    template: Template


class PreviewItem(ApiModel):
    name: str
    phone: str
    rendered_message: str


class PreviewResponse(ApiModel):
    items: list[PreviewItem]
    unknown_placeholders: list[str]
    # Used fields that some valid contacts leave empty: field -> how many.
    missing_values: dict[str, Count] = Field(default_factory=dict)
    # Valid contacts whose filled-in message is over MAX_MESSAGE_LENGTH.
    too_long: Count = 0
    max_message_length: int = MAX_MESSAGE_LENGTH


class CampaignCreateRequest(ApiModel):
    import_id: UploadId
    template: Template
    name: str | None = Field(default=None, max_length=MAX_CAMPAIGN_NAME_LENGTH)


CampaignRunStatus = Literal["pending", "running", "completed", "failed", "cancelled", "interrupted"]


class CampaignStatus(ApiModel):
    id: str
    name: str
    status: CampaignRunStatus
    total: Count
    sent: Count  # every message that went out, confirmed or not
    failed: Count
    # Of `sent`: messages WhatsApp didn't visibly confirm (no tick seen).
    unconfirmed: Count = 0
    current_contact: str | None = None
    created_at: datetime
    last_error: str | None = None


RecipientStatus = Literal["pending", "sending", "sent", "sent_unconfirmed", "failed", "unknown"]


class Recipient(ApiModel):
    name: str
    phone: str
    status: RecipientStatus
    error: str | None = None


class RecipientPage(ApiModel):
    items: list[Recipient]
    total: Count  # recipients matching the filter, across all pages
    limit: int
    offset: Count


WhatsAppState = Literal["disconnected", "starting", "awaiting_qr", "connected", "error"]


class WhatsAppStatus(ApiModel):
    state: WhatsAppState
    connected: bool  # kept for compatibility; equals state == "connected"
    message: str


class AppConfig(ApiModel):
    """Settings the UI needs. Nothing sensitive: no paths, hosts or origins."""

    mode: Literal["local", "demo"]
    sender: Literal["selenium", "dry_run"]
    message_delay_seconds: float
    max_template_length: int
    max_campaign_name_length: int
    max_message_length: int
    max_upload_bytes: int
    max_contacts: int
