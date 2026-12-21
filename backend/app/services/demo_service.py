"""
Housekeeping for the public demo (APP_MODE=demo).

Every visitor shares one demo, so nothing anyone uploads should stay for
long: campaigns and uploads older than `DEMO_RETENTION` are deleted by a
background loop. Campaigns that are still pending or running are kept.
"""

import logging
import threading
from datetime import UTC, datetime, timedelta

from app.services import campaign_service, import_service

logger = logging.getLogger(__name__)

DEMO_RETENTION = timedelta(hours=1)
PURGE_INTERVAL_SECONDS = 10 * 60


def purge_old_data(now: datetime | None = None) -> tuple[int, int]:
    """Delete stopped campaigns and unused uploads older than `DEMO_RETENTION`.

    Returns (campaigns deleted, uploads deleted). Campaigns go first, so the
    uploads they used are no longer in use and go in the same pass.
    """
    cutoff = (now or datetime.now(UTC)) - DEMO_RETENTION
    deleted_campaigns = campaign_service.delete_finished_before(cutoff)
    deleted_imports = import_service.delete_unused_before(cutoff)
    if deleted_campaigns or deleted_imports:
        logger.info(
            "Demo cleanup deleted %d campaign(s) and %d upload(s)",
            deleted_campaigns,
            deleted_imports,
        )
    return deleted_campaigns, deleted_imports


class PurgeLoop:
    """Runs `purge_old_data` at once and then every `interval_seconds` until stopped."""

    def __init__(self, interval_seconds: float = PURGE_INTERVAL_SECONDS) -> None:
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="demo-purge", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        while True:
            try:
                purge_old_data()
            except Exception:  # noqa: BLE001 - one failed pass must not end the cleanup for good
                logger.exception("Demo cleanup failed; trying again later")
            if self._stop.wait(self._interval):
                return
