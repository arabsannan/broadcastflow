"""
Builds the single process-wide sender selected by `settings.sender`.

There is exactly one sender per process (one browser logged into one
WhatsApp account). Routes receive it through FastAPI's `Depends`, which
lets tests substitute a fake via `app.dependency_overrides`.
"""

import threading

from app.core.config import settings
from app.senders.base import MessageSender
from app.senders.dry_run import DryRunSender

_sender: MessageSender | None = None
_sender_lock = threading.Lock()


def get_sender() -> MessageSender:
    global _sender
    with _sender_lock:
        if _sender is None:
            _sender = _create_sender()
        return _sender


def _create_sender() -> MessageSender:
    # The demo check repeats the one in Settings on purpose: demo mode must
    # never reach WhatsApp, even if settings were changed after startup.
    if settings.sender == "dry_run" or settings.app_mode == "demo":
        return DryRunSender(
            delay_seconds=settings.message_delay_seconds,
            failure_rate=settings.dry_run_failure_rate,
        )

    # Imported lazily so dry-run mode never loads Selenium.
    from app.senders.selenium_whatsapp import SeleniumWhatsAppSender

    return SeleniumWhatsAppSender()
