"""Uploaded contact lists ("imports") and their rows."""

import json

from app.db.connection import get_connection, transaction
from app.models.schemas import Contact


def insert(import_id: str, filename: str, created_at: str, contacts: list[Contact]) -> None:
    with transaction() as db:
        db.execute(
            "INSERT INTO imports (id, filename, created_at) VALUES (?, ?, ?)",
            (import_id, filename, created_at),
        )
        db.executemany(
            "INSERT INTO import_contacts"
            " (import_id, position, name, phone, valid, error, fields)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (import_id, i, c.name, c.phone, int(c.valid), c.error, json.dumps(c.fields))
                for i, c in enumerate(contacts)
            ],
        )


def get_contacts(import_id: str) -> list[Contact] | None:
    """The import's contacts in file order, or None if the import doesn't exist."""
    db = get_connection()
    if db.execute("SELECT 1 FROM imports WHERE id = ?", (import_id,)).fetchone() is None:
        return None
    rows = db.execute(
        "SELECT name, phone, valid, error, fields FROM import_contacts"
        " WHERE import_id = ? ORDER BY position",
        (import_id,),
    ).fetchall()
    return [
        Contact(
            name=r["name"],
            phone=r["phone"],
            valid=bool(r["valid"]),
            error=r["error"],
            fields=json.loads(r["fields"]),
        )
        for r in rows
    ]


def delete_unused_before(cutoff: str) -> int:
    """Delete imports created before `cutoff` that no campaign refers to.

    Returns how many were deleted; their contacts go with them (cascade).
    """
    cursor = get_connection().execute(
        "DELETE FROM imports WHERE created_at < ?"
        " AND id NOT IN (SELECT import_id FROM campaigns WHERE import_id IS NOT NULL)",
        (cutoff,),
    )
    return cursor.rowcount
