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
from app.senders import FatalSendError, SendError, selenium_whatsapp
from app.senders.selenium_whatsapp import (
    AWAITING_QR,
    BROWSER_CLOSED,
    CONNECTED,
    DISCONNECTED,
    LAUNCH_FAILED,
    STARTING,
    SeleniumWhatsAppSender,
)
from app.services import campaign_runner, campaign_service, import_service
from tests.helpers import connected_sender

PHONE = "+14155552671"


class FakeMessage:
    """An outgoing chat bubble; `ticked` means WhatsApp shows a sent tick."""

    def __init__(self, ticked: bool) -> None:
        self.ticked = ticked

    def find_elements(self, by: str, value: str) -> list[object]:
        return [object()] if self.ticked and "msg-check" in value else []


class FakeElement:
    def __init__(self, send_keys_error: Exception | None = None, on_enter=None) -> None:
        self.keys: list[str] = []
        self._send_keys_error = send_keys_error
        self._on_enter = on_enter

    def send_keys(self, keys: str) -> None:
        if self._send_keys_error:
            raise self._send_keys_error
        self.keys.append(keys)
        if self._on_enter is not None:
            self._on_enter()


class FakeDriver:
    def __init__(
        self,
        *,
        alive: bool = True,
        get_error: Exception | None = None,
        has_message_box: bool = True,
        send_keys_error: Exception | None = None,
        after_enter: str = "ticked",
        earlier_ticked_messages: int = 0,
        find_elements_error: Exception | None = None,
    ) -> None:
        """`after_enter`: "ticked", "pending" (clock only) or "nothing" (no new bubble)."""
        self.alive = alive
        self.get_error = get_error
        self.has_message_box = has_message_box
        self.message_box = FakeElement(send_keys_error, on_enter=self._message_sent)
        self.urls: list[str] = []
        self.quit_called = False
        self.after_enter = after_enter
        self.outgoing = [FakeMessage(ticked=True) for _ in range(earlier_ticked_messages)]
        self.find_elements_error = find_elements_error

    def _message_sent(self) -> None:
        if self.after_enter != "nothing":
            self.outgoing.append(FakeMessage(ticked=self.after_enter == "ticked"))

    def find_elements(self, by: str, value: str) -> list[FakeMessage]:
        if self.find_elements_error is not None:
            raise self.find_elements_error
        return list(self.outgoing) if "message-out" in value else []

    def quit(self) -> None:
        self.quit_called = True
        if not self.alive:
            raise InvalidSessionIdException("invalid session id")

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
    monkeypatch.setattr(
        SeleniumWhatsAppSender, "_dismiss_continue_to_chat_popup", lambda self: None
    )
    monkeypatch.setattr(selenium_whatsapp, "MESSAGE_BOX_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(selenium_whatsapp, "SEND_CONFIRM_TIMEOUT_SECONDS", 0.05)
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
        "https://web.whatsapp.com/send?phone=14155552671&text=Hi%20Alice%20%26%20co"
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
    import_id = import_service.save_import(
        "contacts.csv", [Contact(name="Alice", phone=PHONE, valid=True)]
    )
    campaign = campaign_service.create_campaign(
        import_id, "Hi {{name}}", connected_sender(), name="Test"
    )
    sender = sender_with(
        FakeDriver(alive=False, get_error=WebDriverException("invalid session id"))
    )

    campaign_runner.run_campaign(campaign.id, sender)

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

    @property
    def window_handles(self) -> list[str]:
        self._enter()
        try:
            return ["main"]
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
        threading.Thread(target=run, args=(sender.status,)),
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=10)
    wait_for_connect(sender)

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
    assert sender.status() is CONNECTED  # establishes the last known state

    sending = threading.Thread(target=sender.send, args=(PHONE, "hi"))
    sending.start()
    assert entered_get.wait(timeout=5)

    started = time.monotonic()
    result = sender.status()
    elapsed = time.monotonic() - started

    release_get.set()
    sending.join(timeout=5)

    assert result is CONNECTED  # cached state, not a fresh browser query
    assert elapsed < 0.5


def test_lost_session_during_send_resets_state_so_connect_can_recover():
    driver = FakeDriver(alive=False, get_error=WebDriverException("gone"))
    sender = sender_with(driver)
    sender._status = CONNECTED

    with pytest.raises(FatalSendError):
        sender.send(PHONE, "hi")

    assert sender.status() is BROWSER_CLOSED
    assert sender._driver is None
    assert driver.quit_called


# --- A4: non-blocking connect, state reporting and recovery -------------------


class ChatListDriver(FakeDriver):
    """A live browser whose chat list (i.e. logged-in state) can be toggled."""

    def __init__(self, logged_in: bool = False) -> None:
        super().__init__()
        self.logged_in = logged_in

    def find_element(self, by: str, value: str) -> FakeElement:
        if "Chat list" in value:
            if self.logged_in:
                return FakeElement()
            raise NoSuchElementException(value)
        return super().find_element(by, value)


def wait_for_connect(sender: SeleniumWhatsAppSender) -> None:
    if sender._connect_thread is not None:
        sender._connect_thread.join(timeout=5)
        assert not sender._connect_thread.is_alive()


def test_connect_returns_immediately_and_reports_progress(monkeypatch):
    release_launch = threading.Event()
    driver = ChatListDriver(logged_in=False)

    def slow_launch(self):
        release_launch.wait(timeout=5)
        return driver

    monkeypatch.setattr(SeleniumWhatsAppSender, "_launch_browser", slow_launch)
    sender = SeleniumWhatsAppSender()

    started = time.monotonic()
    sender.connect()
    assert time.monotonic() - started < 0.5
    assert sender.status() is STARTING  # browser still launching; status does not wait

    release_launch.set()
    wait_for_connect(sender)
    assert sender.status() is AWAITING_QR  # browser open, QR not scanned yet

    driver.logged_in = True  # user scans the QR code
    assert sender.status() is CONNECTED


def test_repeated_connect_calls_launch_only_one_browser(monkeypatch):
    release_launch = threading.Event()
    launches: list[int] = []

    def slow_launch(self):
        launches.append(1)
        release_launch.wait(timeout=5)
        return ChatListDriver(logged_in=True)

    monkeypatch.setattr(SeleniumWhatsAppSender, "_launch_browser", slow_launch)
    sender = SeleniumWhatsAppSender()

    for _ in range(5):
        sender.connect()
    release_launch.set()
    wait_for_connect(sender)
    sender.connect()  # already connected: verifies, does not relaunch
    wait_for_connect(sender)

    assert len(launches) == 1
    assert sender.status() is CONNECTED


def test_browser_launch_failure_is_reported_as_error_state(monkeypatch, caplog):
    def failing_launch(self):
        raise WebDriverException("chrome binary not found at /secret/path")

    monkeypatch.setattr(SeleniumWhatsAppSender, "_launch_browser", failing_launch)
    sender = SeleniumWhatsAppSender()

    sender.connect()
    wait_for_connect(sender)

    assert sender.status() is LAUNCH_FAILED
    assert "/secret/path" not in sender.status().message  # details only in the log
    assert "/secret/path" in caplog.text


def test_closed_browser_is_detected_and_connect_relaunches_it(monkeypatch):
    dead = FakeDriver(alive=False)
    sender = sender_with(dead)
    sender._status = CONNECTED

    assert sender.status() is BROWSER_CLOSED  # detected on the next status check
    assert sender._driver is None

    fresh = ChatListDriver(logged_in=True)
    monkeypatch.setattr(SeleniumWhatsAppSender, "_launch_browser", lambda self: fresh)
    sender.connect()
    wait_for_connect(sender)

    assert sender._driver is fresh
    assert sender.status() is CONNECTED


def test_connect_replaces_a_dead_browser_it_has_not_noticed_yet(monkeypatch):
    sender = sender_with(FakeDriver(alive=False))
    fresh = ChatListDriver(logged_in=True)
    monkeypatch.setattr(SeleniumWhatsAppSender, "_launch_browser", lambda self: fresh)

    sender.connect()
    wait_for_connect(sender)

    assert sender._driver is fresh
    assert sender.status() is CONNECTED


def test_disconnect_closes_browser_and_blocks_sending():
    driver = ChatListDriver(logged_in=True)
    sender = sender_with(driver)

    sender.disconnect()

    assert driver.quit_called
    assert sender.status() is DISCONNECTED
    with pytest.raises(FatalSendError, match="not started"):
        sender.send(PHONE, "hi")


# --- C9: best-effort confirmation that the message left --------------------------


@pytest.mark.parametrize(
    ("driver_options", "confirmed"),
    [
        ({"after_enter": "ticked"}, True),
        ({"after_enter": "pending"}, False),  # still the clock icon
        ({"after_enter": "nothing"}, False),  # no new bubble appeared
        # An older ticked message in the chat must not count as this one.
        ({"after_enter": "nothing", "earlier_ticked_messages": 3}, False),
        ({"after_enter": "ticked", "earlier_ticked_messages": 3}, True),
    ],
)
def test_send_reports_whether_whatsapp_confirmed_it(driver_options, confirmed):
    assert sender_with(FakeDriver(**driver_options)).send(PHONE, "hi") is confirmed


def test_broken_confirmation_selector_degrades_to_unconfirmed_not_failure():
    driver = FakeDriver()
    sender = sender_with(driver)
    original = driver.find_elements
    calls = {"n": 0}

    def flaky(by, value):
        calls["n"] += 1
        if calls["n"] > 1:  # the count before Enter works; the wait afterwards breaks
            raise WebDriverException("selector exploded")
        return original(by, value)

    driver.find_elements = flaky

    assert sender.send(PHONE, "hi") is False
    assert driver.message_box.keys == [Keys.ENTER]


# --- C11: safe deep link ---------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "encoded"),
    [
        ("Hi", "Hi"),
        ("50% off + free & fast?", "50%25%20off%20%2B%20free%20%26%20fast%3F"),
        ("Line 1\nLine 2", "Line%201%0ALine%202"),
        ("✓ #1", "%E2%9C%93%20%231"),
    ],
)
def test_deep_link_uses_digits_only_and_encodes_the_text(message, encoded):
    url = selenium_whatsapp.deep_link("+233241234567", message)

    assert url == f"https://web.whatsapp.com/send?phone=233241234567&text={encoded}"
    assert "+" not in url.split("&text=")[0]
