"""
Stores uploaded contact lists ("imports") so they survive a restart, and
removes old ones nobody uses. Parsing files is `contact_import_service`'s job.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from app.core.errors import NotFoundError
from app.db.repositories import imports
from app.models.schemas import Contact

logger = logging.getLogger(__name__)

# Imports older than this that no campaign uses are deleted.
IMPORT_RETENTION = timedelta(hours=24)


def save_import(filename: str, contacts: list[Contact]) -> str:
    """Store the contacts and return the new import's id.

    Old unused imports are cleaned up first, so no scheduler is needed.
    """
    delete_expired_imports()
    import_id = str(uuid.uuid4())
    imports.insert(
        import_id, filename, datetime.now(UTC).isoformat(timespec="microseconds"), contacts
    )
    return import_id


def get_import_contacts(import_id: str) -> list[Contact]:
    contacts = imports.get_contacts(import_id)
    if contacts is None:
        raise NotFoundError(
            "Unknown upload. Please upload your contacts again.", code="upload_not_found"
        )
    return contacts


def delete_expired_imports(now: datetime | None = None) -> int:
    """Delete imports older than `IMPORT_RETENTION` that no campaign uses."""
    return delete_unused_before((now or datetime.now(UTC)) - IMPORT_RETENTION)


def delete_unused_before(cutoff: datetime) -> int:
    """Delete imports created before `cutoff` that no campaign uses."""
    deleted = imports.delete_unused_before(cutoff.isoformat(timespec="microseconds"))
    if deleted:
        logger.info("Deleted %d expired import(s)", deleted)
    return deleted
