"""One row per person a campaign sends to, with the exact message they get."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from app.db.connection import get_connection

RecipientState = Literal["pending", "sending", "sent", "sent_unconfirmed", "failed", "unknown"]


@dataclass(frozen=True)
class NewRecipient:
    name: str
    phone: str
    message: str


@dataclass(frozen=True)
class RecipientRecord:
    id: int
    campaign_id: str
    position: int
    name: str
    phone: str
    message: str
    status: RecipientState
    error: str | None


_COLUMNS = "id, campaign_id, position, name, phone, message, status, error"


def insert_many(campaign_id: str, recipients: list[NewRecipient]) -> None:
    get_connection().executemany(
        "INSERT INTO recipients (campaign_id, position, name, phone, message)"
        " VALUES (?, ?, ?, ?, ?)",
        [(campaign_id, i, r.name, r.phone, r.message) for i, r in enumerate(recipients)],
    )


def list_for_campaign(
    campaign_id: str,
    status: RecipientState | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[RecipientRecord]:
    query = f"SELECT {_COLUMNS} FROM recipients WHERE campaign_id = ?"
    params: list[object] = [campaign_id]
    if status is not None:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY position LIMIT ? OFFSET ?"
    params += [-1 if limit is None else limit, offset]
    rows = get_connection().execute(query, params).fetchall()
    return [RecipientRecord(**dict(row)) for row in rows]


def count_for_campaign(campaign_id: str, status: RecipientState | None = None) -> int:
    query = "SELECT COUNT(*) FROM recipients WHERE campaign_id = ?"
    params: list[object] = [campaign_id]
    if status is not None:
        query += " AND status = ?"
        params.append(status)
    return int(get_connection().execute(query, params).fetchone()[0])


def set_status(recipient_id: int, status: RecipientState, error: str | None = None) -> None:
    get_connection().execute(
        "UPDATE recipients SET status = ?, error = ? WHERE id = ?", (status, error, recipient_id)
    )


def status_counts(campaign_ids: list[str] | None = None) -> dict[str, dict[str, int]]:
    """{campaign_id: {status: count}} in one grouped query (all campaigns if None)."""
    query = "SELECT campaign_id, status, COUNT(*) AS n FROM recipients"
    params: list[str] = []
    if campaign_ids is not None:
        if not campaign_ids:
            return {}
        query += f" WHERE campaign_id IN ({', '.join('?' for _ in campaign_ids)})"
        params = campaign_ids
    query += " GROUP BY campaign_id, status"
    counts: dict[str, dict[str, int]] = defaultdict(dict)
    for row in get_connection().execute(query, params).fetchall():
        counts[row["campaign_id"]][row["status"]] = row["n"]
    return dict(counts)
