"""
API behaviour of the WhatsApp connection endpoints (A4).
"""

import threading
import time

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.senders import get_sender
from app.senders.selenium_whatsapp import SeleniumWhatsAppSender
from app.services import campaign_service
from tests.helpers import connected_sender

CSV = "name,number\nAlice,+14155552671\n"


class LoggedInDriver:
    """Fake browser that is alive and already logged in to WhatsApp Web."""

    @property
    def window_handles(self) -> list[str]:
        return ["main"]

    def find_element(self, by: str, value: str) -> object:
        return object()

    def quit(self) -> None:
        pass


def test_connect_returns_at_once_and_other_endpoints_stay_responsive(monkeypatch):
    release_launch = threading.Event()

    def slow_launch(self):
        release_launch.wait(timeout=10)
        return LoggedInDriver()

    monkeypatch.setattr(settings, "sender", "selenium")
    monkeypatch.setattr(SeleniumWhatsAppSender, "_launch_browser", slow_launch)
    client = TestClient(app)  # real factory wiring, no dependency override

    try:
        started = time.monotonic()
        response = client.post("/api/whatsapp/connect")
        assert time.monotonic() - started < 1.0
        assert response.status_code == 202
        assert response.json()["state"] == "starting"

        # While Chrome is still "launching", every other endpoint answers promptly.
        for path in ("/api/health", "/api/whatsapp/status", "/api/campaigns"):
            started = time.monotonic()
            assert client.get(path).status_code == 200
            assert time.monotonic() - started < 0.5, path
        assert client.get("/api/whatsapp/status").json()["state"] == "starting"
    finally:
        release_launch.set()
        sender = get_sender()
        assert isinstance(sender, SeleniumWhatsAppSender)
        assert sender._connect_thread is not None
        sender._connect_thread.join(timeout=5)

    status = client.get("/api/whatsapp/status").json()
    assert (status["state"], status["connected"]) == ("connected", True)


def test_disconnect_returns_disconnected_state(client):
    client.post("/api/whatsapp/connect")

    response = client.post("/api/whatsapp/disconnect")

    assert response.status_code == 200
    assert response.json()["state"] == "disconnected"
    assert client.get("/api/whatsapp/status").json()["connected"] is False


def test_disconnect_is_refused_while_a_campaign_is_active(client):
    client.post("/api/whatsapp/connect")
    session_id = client.post(
        "/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")}
    ).json()["session_id"]
    campaign_service.create_campaign(session_id, "Hi {{name}}", connected_sender(), name="Sending")  # pending = active

    response = client.post("/api/whatsapp/disconnect")

    assert response.status_code == 409
    assert "campaign is still sending" in response.json()["detail"]
    assert client.get("/api/whatsapp/status").json()["state"] == "connected"
