"""Shared test helpers (import as `from tests.helpers import ...`)."""

from typing import Any

from fastapi.testclient import TestClient

from app.core.security import CLIENT_HEADER
from app.main import app
from app.senders.dry_run import DryRunSender


def connected_sender() -> DryRunSender:
    """An instant dry-run sender that is already connected."""
    sender = DryRunSender()
    sender.connect()
    return sender


def make_client(**kwargs: Any) -> TestClient:
    """A TestClient that looks like the real frontend: a loopback host and the
    client header that state-changing requests need (A6)."""
    kwargs.setdefault("base_url", "http://localhost")
    kwargs.setdefault("headers", {CLIENT_HEADER: "test"})
    return TestClient(app, **kwargs)
