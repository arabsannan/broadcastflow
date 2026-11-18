"""
Request/response shapes for the API.

Keeping these separate from the service logic means the frontend
contract (what JSON looks like) can be reviewed in one place, without
wading through business logic.
"""

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field

# Request size limits (oversized values are rejected with 422 validation_error).
MAX_TEMPLATE_LENGTH = 4096  # frontend/src/components/TemplateEditor.tsx mirrors this
MAX_CAMPAIGN_NAME_LENGTH = 100

UploadId = Annotated[str, Field(min_length=1, max_length=64)]
Template = Annotated[str, Field(max_length=MAX_TEMPLATE_LENGTH)]


class Contact(BaseModel):
    name: str
    phone: str
    valid: bool
    error: Optional[str] = None


class UploadResponse(BaseModel):
    session_id: str
    total: int
    valid_count: int
    invalid_count: int
    contacts: list[Contact]


class PreviewRequest(BaseModel):
    session_id: UploadId
    template: Template


class PreviewItem(BaseModel):
    name: str
    phone: str
    rendered_message: str


class PreviewResponse(BaseModel):
    items: list[PreviewItem]
    unknown_placeholders: list[str]


class CampaignCreateRequest(BaseModel):
    session_id: UploadId
    template: Template
    name: Optional[str] = Field(default=None, max_length=MAX_CAMPAIGN_NAME_LENGTH)


class CampaignStatus(BaseModel):
    id: str
    name: str
    status: str  # "pending" | "running" | "completed" | "failed"
    total: int
    sent: int
    failed: int
    current_contact: Optional[str] = None
    created_at: str
    last_error: Optional[str] = None


class WhatsAppStatus(BaseModel):
    state: Literal["disconnected", "starting", "awaiting_qr", "connected", "error"]
    connected: bool  # kept for compatibility; equals state == "connected"
    message: str