"""Campaign rows. Counts come from the recipients repository."""

from dataclasses import dataclass
from typing import Literal

from app.db.connection import get_connection

CampaignState = Literal["pending", "running", "completed", "failed", "cancelled", "interrupted"]
ACTIVE_STATES: tuple[CampaignState, ...] = ("pending", "running")
_UPDATABLE = frozenset({"status", "current_contact", "last_error"})


@dataclass(frozen=True)
class CampaignRecord:
    id: str
    import_id: str | None
    name: str
    template: str
    status: CampaignState
    current_contact: str | None
    last_error: str | None
    created_at: str


_COLUMNS = "id, import_id, name, template, status, current_contact, last_error, created_at"


def insert(record: CampaignRecord) -> None:
    get_connection().execute(
        f"INSERT INTO campaigns ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            record.id,
            record.import_id,
            record.name,
            record.template,
            record.status,
            record.current_contact,
            record.last_error,
            record.created_at,
        ),
    )


def get(campaign_id: str) -> CampaignRecord | None:
    row = (
        get_connection()
        .execute(f"SELECT {_COLUMNS} FROM campaigns WHERE id = ?", (campaign_id,))
        .fetchone()
    )
    return None if row is None else CampaignRecord(**dict(row))


def list_all() -> list[CampaignRecord]:
    """Newest first."""
    rows = (
        get_connection()
        .execute(f"SELECT {_COLUMNS} FROM campaigns ORDER BY created_at DESC")
        .fetchall()
    )
    return [CampaignRecord(**dict(row)) for row in rows]


def update(campaign_id: str, **fields: str | None) -> None:
    """Update `status`, `current_contact` and/or `last_error`."""
    unknown = set(fields) - _UPDATABLE
    if unknown or not fields:
        raise ValueError(f"Cannot update campaign columns: {sorted(unknown) or 'none given'}")
    assignments = ", ".join(f"{column} = ?" for column in fields)
    get_connection().execute(
        f"UPDATE campaigns SET {assignments} WHERE id = ?", (*fields.values(), campaign_id)
    )


def has_active() -> bool:
    placeholders = ", ".join("?" for _ in ACTIVE_STATES)
    row = (
        get_connection()
        .execute(f"SELECT 1 FROM campaigns WHERE status IN ({placeholders}) LIMIT 1", ACTIVE_STATES)
        .fetchone()
    )
    return row is not None
