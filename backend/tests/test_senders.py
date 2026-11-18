import random
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.senders import FatalSendError, MessageSender, SendError, factory, get_sender
from app.senders.dry_run import DryRunSender

PHONE = "+14155552671"
BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_dry_run_sender_sends_once_connected():
    sender = DryRunSender()

    sender.connect()
    assert sender.status().state == "connected"
    assert "dry run" in sender.status().message
    sender.send(PHONE, "hello")  # does not raise


def test_dry_run_sender_refuses_to_send_before_connect():
    sender = DryRunSender()

    assert sender.status().state == "disconnected"
    with pytest.raises(FatalSendError, match="not started"):
        sender.send(PHONE, "hello")


def test_dry_run_sender_refuses_to_send_after_disconnect():
    sender = DryRunSender()
    sender.connect()

    sender.disconnect()

    assert sender.status().state == "disconnected"
    with pytest.raises(FatalSendError):
        sender.send(PHONE, "hello")


def test_dry_run_simulated_failures_affect_only_one_contact():
    sender = DryRunSender(failure_rate=1.0)
    sender.connect()

    with pytest.raises(SendError) as exc_info:
        sender.send(PHONE, "hello")

    assert not isinstance(exc_info.value, FatalSendError)


def test_dry_run_sender_with_full_failure_rate_always_fails():
    sender = DryRunSender(failure_rate=1.0)
    sender.connect()

    with pytest.raises(SendError, match="Simulated delivery failure"):
        sender.send(PHONE, "hello")


def test_dry_run_sender_failures_are_reproducible_with_a_seeded_rng():
    def outcomes(seed: int) -> list[bool]:
        sender = DryRunSender(failure_rate=0.5, rng=random.Random(seed))
        sender.connect()
        results = []
        for _ in range(20):
            try:
                sender.send(PHONE, "hello")
                results.append(True)
            except SendError:
                results.append(False)
        return results

    first = outcomes(seed=42)
    assert first == outcomes(seed=42)
    assert True in first and False in first


@pytest.mark.parametrize(
    "kwargs",
    [{"failure_rate": -0.1}, {"failure_rate": 1.1}, {"delay_seconds": -1}],
)
def test_dry_run_sender_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        DryRunSender(**kwargs)


def test_both_senders_satisfy_the_message_sender_protocol():
    from app.senders.selenium_whatsapp import SeleniumWhatsAppSender

    # Constructing the Selenium sender does not launch Chrome.
    assert isinstance(SeleniumWhatsAppSender(), MessageSender)
    assert isinstance(DryRunSender(), MessageSender)


def test_factory_builds_dry_run_sender_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "sender", "dry_run")
    monkeypatch.setattr(settings, "dry_run_failure_rate", 0.25)

    sender = get_sender()

    assert isinstance(sender, DryRunSender)
    assert sender._failure_rate == 0.25


def test_factory_builds_selenium_sender_from_settings(monkeypatch):
    from app.senders.selenium_whatsapp import SeleniumWhatsAppSender

    monkeypatch.setattr(settings, "sender", "selenium")

    assert isinstance(get_sender(), SeleniumWhatsAppSender)


def test_factory_returns_one_shared_sender(monkeypatch):
    monkeypatch.setattr(settings, "sender", "dry_run")

    assert get_sender() is get_sender()
    assert factory._sender is get_sender()


def test_dry_run_path_never_imports_selenium():
    """The campaign service, routes and dry-run sender must not load Selenium."""
    code = (
        "import sys\n"
        "from app.core.config import settings\n"
        "settings.sender = 'dry_run'\n"
        "import app.main\n"
        "from app.senders import get_sender\n"
        "get_sender()\n"
        "loaded = [m for m in sys.modules if m.split('.')[0] == 'selenium']\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=BACKEND_DIR
    )
    assert result.returncode == 0, result.stderr


def test_status_endpoint_uses_configured_selenium_sender_without_launching_chrome(
    monkeypatch,
):
    from app.senders.selenium_whatsapp import SeleniumWhatsAppSender

    monkeypatch.setattr(settings, "sender", "selenium")
    client = TestClient(app)  # no dependency override: real factory wiring

    response = client.get("/api/whatsapp/status")

    assert response.json()["state"] == "disconnected"
    assert response.json()["connected"] is False
    sender = get_sender()
    assert isinstance(sender, SeleniumWhatsAppSender)
    assert sender._driver is None
