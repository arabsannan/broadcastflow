"""Upload a contacts file and preview a template against it."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, UploadFile

from app.api.dependencies import limit_uploads
from app.core.config import settings
from app.core.errors import PayloadTooLargeError
from app.models.schemas import (
    PreviewItem,
    PreviewRequest,
    PreviewResponse,
    UploadResponse,
)
from app.services import (
    contact_import_service,
    import_service,
    template_service,
)

router = APIRouter()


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
@router.post("/upload", response_model=UploadResponse, dependencies=[Depends(limit_uploads)])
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
