"""
SeleniumWhatsAppSender tests against a fake WebDriver: no Chrome is launched.

They pin down how browser failures are classified: a failure for one
contact is a plain `SendError`; a lost browser session is a `FatalSendError`.
"""

import threading
import time

import pytest
from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchElementException,
    StaleElementReferenceException,
    WebDriverException,
)
from selenium.webdriver.common.keys import Keys

from app.core.config import settings
from app.models.schemas import Contact
from app.senders import FatalSendError, SendError
from app.senders import selenium_whatsapp
from app.senders.selenium_whatsapp import SeleniumWhatsAppSender
from app.services import campaign_service

PHONE = "+14155552671"


class FakeElement:
    def __init__(self, send_keys_error: Exception | None = None) -> None:
        self.keys: list[str] = []
        self._send_keys_error = send_keys_error

    def send_keys(self, keys: str) -> None:
        if self._send_keys_error:
            raise self._send_keys_error
        self.keys.append(keys)


class FakeDriver:
    def __init__(
        self,
        *,
        alive: bool = True,
        get_error: Exception | None = None,
        has_message_box: bool = True,
        send_keys_error: Exception | None = None,
    ) -> None:
        self.alive = alive
        self.get_error = get_error
        self.has_message_box = has_message_box
        self.message_box = FakeElement(send_keys_error)
        self.urls: list[str] = []

    def get(self, url: str) -> None:
        self.urls.append(url)
        if self.get_error:
            raise self.get_error

    @property
    def window_handles(self) -> list[str]:
        if not self.alive:
            raise InvalidSessionIdException("invalid session id")
        return ["main"]

    def find_element(self, by: str, value: str) -> FakeElement:
        if self.has_message_box and "compose-box" in value:
            return self.message_box
        raise NoSuchElementException(value)


@pytest.fixture(autouse=True)
def fast_selenium(monkeypatch):
    """Remove real waits so tests run instantly."""
    monkeypatch.setattr(SeleniumWhatsAppSender, "_dismiss_continue_to_chat_popup", lambda self: None)
    monkeypatch.setattr(selenium_whatsapp, "MESSAGE_BOX_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(settings, "message_delay_seconds", 0)
    monkeypatch.setattr(selenium_whatsapp.time, "sleep", lambda _seconds: None)


def sender_with(driver: FakeDriver) -> SeleniumWhatsAppSender:
    sender = SeleniumWhatsAppSender()
    sender._driver = driver  # type: ignore[assignment]
    return sender


def test_send_opens_deep_link_and_presses_enter():
    driver = FakeDriver()

    sender_with(driver).send(PHONE, "Hi Alice & co")

    assert driver.urls == [
        "https://web.whatsapp.com/send?phone=+14155552671&text=Hi%20Alice%20%26%20co"
    ]
    assert driver.message_box.keys == [Keys.ENTER]


def test_send_without_a_started_session_is_fatal():
    with pytest.raises(FatalSendError, match="not started"):
        SeleniumWhatsAppSender().send(PHONE, "hi")


def test_chat_that_never_opens_fails_only_that_contact():
    sender = sender_with(FakeDriver(has_message_box=False))

    with pytest.raises(SendError, match="Could not open chat") as exc_info:
        sender.send(PHONE, "hi")

    assert not isinstance(exc_info.value, FatalSendError)


def test_navigation_error_with_dead_browser_is_fatal():
    error = WebDriverException("chrome not reachable")
    sender = sender_with(FakeDriver(alive=False, get_error=error))

    with pytest.raises(FatalSendError, match="session was lost") as exc_info:
        sender.send(PHONE, "hi")

    assert exc_info.value.__cause__ is error


def test_navigation_error_with_live_browser_fails_only_that_contact():
    sender = sender_with(FakeDriver(alive=True, get_error=WebDriverException("net::ERR")))

    with pytest.raises(SendError, match="Could not send message") as exc_info:
        sender.send(PHONE, "hi")

    assert not isinstance(exc_info.value, FatalSendError)


def test_browser_dying_mid_send_is_fatal():
    driver = FakeDriver(alive=False, send_keys_error=StaleElementReferenceException("gone"))

    with pytest.raises(FatalSendError):
        sender_with(driver).send(PHONE, "hi")


def test_campaign_fails_instead_of_hanging_when_browser_is_closed():
    """Regression for the audit finding: a dead browser left campaigns 'running' forever."""
    session_id = campaign_service.store_session(
        [Contact(name="Alice", phone=PHONE, valid=True)]
    )
    campaign = campaign_service.create_campaign(session_id, "Test")
    sender = sender_with(FakeDriver(alive=False, get_error=WebDriverException("invalid session id")))

    campaign_service.run_campaign(campaign.id, session_id, "Hi {{name}}", sender)

    result = campaign_service.get_campaign(campaign.id)
    assert (result.status, result.sent, result.failed) == ("failed", 0, 0)
    assert result.last_error == (
        "Campaign stopped: WhatsApp browser session was lost (was the browser closed?)"
    )
    assert result.current_contact is None


# --- A3: browser access is serialised ----------------------------------------


class ConcurrencyTrackingDriver(FakeDriver):
    """Records the maximum number of driver calls in progress at once."""

    def __init__(self) -> None:
        super().__init__()
        self._guard = threading.Lock()
        self._active = 0
        self.max_active = 0

    def _enter(self) -> None:
        with self._guard:
            self._active += 1
            self.max_active = max(self.max_active, self._active)
        threading.Event().wait(0.002)  # widen the window for overlaps (time.sleep is patched)

    def _exit(self) -> None:
        with self._guard:
            self._active -= 1

    def get(self, url: str) -> None:
        self._enter()
        try:
            super().get(url)
        finally:
            self._exit()

    def find_element(self, by: str, value: str) -> FakeElement:
        self._enter()
        try:
            if "Chat list" in value:
                return FakeElement()
            return super().find_element(by, value)
        finally:
            self._exit()


def test_concurrent_sends_connects_and_status_checks_never_overlap_on_the_driver():
    driver = ConcurrencyTrackingDriver()
    sender = sender_with(driver)
    errors: list[BaseException] = []

    def run(fn) -> None:
        try:
            for _ in range(10):
                fn()
        except BaseException as exc:  # noqa: BLE001 - surfaced via assertion below
            errors.append(exc)

    workers = [
        threading.Thread(target=run, args=(lambda: sender.send(PHONE, "hi"),)),
        threading.Thread(target=run, args=(lambda: sender.send(PHONE, "hello"),)),
        threading.Thread(target=run, args=(sender.connect,)),
        threading.Thread(target=run, args=(sender.is_connected,)),
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=10)

    assert errors == []
    assert driver.max_active == 1
    assert len(driver.urls) == 20


def test_status_check_does_not_wait_for_an_in_progress_send():
    entered_get = threading.Event()
    release_get = threading.Event()

    class BlockingDriver(FakeDriver):
        def get(self, url: str) -> None:
            entered_get.set()
            release_get.wait(timeout=5)
            super().get(url)

        def find_element(self, by: str, value: str) -> FakeElement:
            if "Chat list" in value:
                return FakeElement()
            return super().find_element(by, value)

    sender = sender_with(BlockingDriver())
    assert sender.is_connected() is True  # establishes the last known state

    sending = threading.Thread(target=sender.send, args=(PHONE, "hi"))
    sending.start()
    assert entered_get.wait(timeout=5)

    started = time.monotonic()
    result = sender.is_connected()
    elapsed = time.monotonic() - started

    release_get.set()
    sending.join(timeout=5)

    assert result is True  # cached state, not a fresh browser query
    assert elapsed < 0.5


def test_lost_session_updates_last_known_connection_state():
    driver = FakeDriver(alive=False, get_error=WebDriverException("gone"))
    sender = sender_with(driver)
    sender._last_known_connected = True

    with pytest.raises(FatalSendError):
        sender.send(PHONE, "hi")

    assert sender._last_known_connected is False
