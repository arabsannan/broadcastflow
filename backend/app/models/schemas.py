"""
Request/response shapes for the API.

Keeping these separate from the service logic means the frontend
contract (what JSON looks like) can be reviewed in one place, without
wading through business logic.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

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


class Contact(BaseModel):
    name: str
    phone: str
    valid: bool
    error: str | None = None
    # Values of the file's other columns, keyed by normalised field name.
    fields: dict[str, str] = Field(default_factory=dict)


class UploadResponse(BaseModel):
    import_id: str
    fields: list[str]  # every merge field the template can use, in column order
    total: int
    valid_count: int
    invalid_count: int
    contacts: list[Contact]


class PreviewRequest(BaseModel):
    import_id: UploadId
    template: Template


class PreviewItem(BaseModel):
    name: str
    phone: str
    rendered_message: str


class PreviewResponse(BaseModel):
    items: list[PreviewItem]
    unknown_placeholders: list[str]
    # Used fields that some valid contacts leave empty: field -> how many.
    missing_values: dict[str, int] = Field(default_factory=dict)
    # Valid contacts whose filled-in message is over MAX_MESSAGE_LENGTH.
    too_long: int = 0
    max_message_length: int = MAX_MESSAGE_LENGTH


class CampaignCreateRequest(BaseModel):
    import_id: UploadId
    template: Template
    name: str | None = Field(default=None, max_length=MAX_CAMPAIGN_NAME_LENGTH)


CampaignRunStatus = Literal["pending", "running", "completed", "failed", "cancelled", "interrupted"]


class CampaignStatus(BaseModel):
    id: str
    name: str
    status: CampaignRunStatus
    total: int
    sent: int  # every message that went out, confirmed or not
    failed: int
    # Of `sent`: messages WhatsApp didn't visibly confirm (no tick seen).
    unconfirmed: int = 0
    current_contact: str | None = None
    created_at: str
    last_error: str | None = None


RecipientStatus = Literal["pending", "sending", "sent", "sent_unconfirmed", "failed", "unknown"]


class Recipient(BaseModel):
    name: str
    phone: str
    status: RecipientStatus
    error: str | None = None


class RecipientPage(BaseModel):
    items: list[Recipient]
    total: int  # recipients matching the filter, across all pages
    limit: int
    offset: int


class WhatsAppStatus(BaseModel):
    state: Literal["disconnected", "starting", "awaiting_qr", "connected", "error"]
    connected: bool  # kept for compatibility; equals state == "connected"
    message: str
