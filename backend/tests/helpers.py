"""Shared test helpers (import as `from tests.helpers import ...`)."""

from app.senders.dry_run import DryRunSender


def connected_sender() -> DryRunSender:
    """An instant dry-run sender that is already connected."""
    sender = DryRunSender()
    sender.connect()
    return sender
