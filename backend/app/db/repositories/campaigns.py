"""Campaign rows. Counts come from the recipients repository."""

import sqlite3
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


@dataclass(frozen=True)
class CampaignWithCounts:
    campaign: CampaignRecord
    total: int
    sent: int  # confirmed + unconfirmed
    failed: int
    unconfirmed: int


# Counts are derived from recipient rows in the same query, so they always
# equal the sum of recipient statuses and listing costs one query.
_WITH_COUNTS = f"""
    SELECT {", ".join(f"c.{col.strip()}" for col in _COLUMNS.split(","))},
           COUNT(r.id) AS total,
           COALESCE(SUM(r.status IN ('sent', 'sent_unconfirmed')), 0) AS sent,
           COALESCE(SUM(r.status = 'failed'), 0) AS failed,
           COALESCE(SUM(r.status = 'sent_unconfirmed'), 0) AS unconfirmed
    FROM campaigns c LEFT JOIN recipients r ON r.campaign_id = c.id
"""


def _with_counts(row: sqlite3.Row) -> CampaignWithCounts:
    data = dict(row)
    counts = {key: int(data.pop(key)) for key in ("total", "sent", "failed", "unconfirmed")}
    return CampaignWithCounts(campaign=CampaignRecord(**data), **counts)


def get_with_counts(campaign_id: str) -> CampaignWithCounts | None:
    row = (
        get_connection()
        .execute(f"{_WITH_COUNTS} WHERE c.id = ? GROUP BY c.id", (campaign_id,))
        .fetchone()
    )
    return None if row is None else _with_counts(row)


def list_with_counts() -> list[CampaignWithCounts]:
    """Every campaign with its counts, newest first, in a single query."""
    rows = (
        get_connection()
        .execute(f"{_WITH_COUNTS} GROUP BY c.id ORDER BY c.created_at DESC")
        .fetchall()
    )
    return [_with_counts(row) for row in rows]


def delete_finished_before(cutoff: str) -> int:
    """Delete campaigns created before `cutoff` that are not pending or running.

    Returns how many were deleted; their recipients go with them (cascade).
    """
    placeholders = ", ".join("?" for _ in ACTIVE_STATES)
    cursor = get_connection().execute(
        f"DELETE FROM campaigns WHERE created_at < ? AND status NOT IN ({placeholders})",
        (cutoff, *ACTIVE_STATES),
    )
    return cursor.rowcount


def interrupt_active(message: str) -> int:
    """Mark every pending/running campaign interrupted (startup recovery)."""
    placeholders = ", ".join("?" for _ in ACTIVE_STATES)
    cursor = get_connection().execute(
        f"UPDATE campaigns SET status = 'interrupted', current_contact = NULL, last_error = ?"
        f" WHERE status IN ({placeholders})",
        (message, *ACTIVE_STATES),
    )
    return cursor.rowcount
