"""
SQLite connections and schema migrations.

- One connection per thread (`sqlite3` connections must not be shared
  between threads), opened lazily and reused.
- WAL journal so the API can read while a campaign is writing;
  `foreign_keys=ON` so cascades and references are enforced.
- Connections run in autocommit mode; multi-statement writes use
  `transaction()`.
- Migrations are numbered `migrations/NNN_*.sql` files. `PRAGMA user_version`
  records the last one applied; newer files are applied in order, each in
  its own transaction, the first time a database file is opened.
"""

import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.core.config import settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_MIGRATION_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")
BUSY_TIMEOUT_MS = 5000

_local = threading.local()
_migrated_paths: set[Path] = set()
_migrate_lock = threading.Lock()


def get_connection() -> sqlite3.Connection:
    """This thread's connection to `settings.db_path`, migrated to the latest schema."""
    path = Path(settings.db_path)
    cached: tuple[Path, sqlite3.Connection] | None = getattr(_local, "connection", None)
    if cached is not None and cached[0] == path:
        return cached[1]
    if cached is not None:
        cached[1].close()

    connection = _open(path)
    _local.connection = (path, connection)
    with _migrate_lock:
        if path not in _migrated_paths:
            migrate(connection)
            _migrated_paths.add(path)
    return connection


def _open(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, isolation_level=None, timeout=BUSY_TIMEOUT_MS / 1000)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    return connection


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Run several statements atomically (BEGIN IMMEDIATE ... COMMIT/ROLLBACK)."""
    connection = get_connection()
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")


def available_migrations() -> list[tuple[int, Path]]:
    migrations = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = _MIGRATION_NAME.match(path.name)
        if match is None:
            raise RuntimeError(f"Badly named migration file: {path.name}")
        migrations.append((int(match.group(1)), path))
    return sorted(migrations)


def schema_version(connection: sqlite3.Connection) -> int:
    return int(connection.execute("PRAGMA user_version").fetchone()[0])


def migrate(connection: sqlite3.Connection) -> int:
    """Apply every migration newer than the database. Returns the new version."""
    current = schema_version(connection)
    for version, path in available_migrations():
        if version <= current:
            continue
        script = path.read_text(encoding="utf-8")
        try:
            connection.executescript(
                f"BEGIN IMMEDIATE;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;"
            )
        except sqlite3.Error:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        current = version
    return current


def close_thread_connection() -> None:
    """Close this thread's connection (tests and shutdown)."""
    cached = getattr(_local, "connection", None)
    if cached is not None:
        cached[1].close()
        _local.connection = None


def forget_migrated_paths() -> None:
    """Make the next connection re-check migrations (tests only)."""
    with _migrate_lock:
        _migrated_paths.clear()
