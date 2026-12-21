"""
The real `MessageSender`: drives WhatsApp Web through a persistent
Selenium browser session.

Design notes (read this before you touch WhatsApp DOM selectors):

1. WhatsApp Web has no unauthenticated API — this drives the real web
   app in a real browser. There is no way around the one-time QR scan
   on first login; that's a WhatsApp constraint, not a bug in this code.
2. Instead of clicking the search box and typing a number (fragile,
   depends on WhatsApp's current DOM), we use WhatsApp's own
   "click to chat" deep link: `web.whatsapp.com/send?phone=<number>`.
   This opens the right conversation directly and is far less brittle.
3. There is one instance per process, created by
   `app.senders.factory.get_sender()` — never instantiate this
   per-request. There should only ever be one browser tab logged into
   one WhatsApp account for the app's lifetime.
4. WhatsApp regularly changes CSS class names, which is why the
   selectors below prefer stable `aria-label`/`data-testid`-style
   attributes over class names. Even so, expect to need to update these
   if WhatsApp ships a redesign — that's worth a line in your README,
   not something to hide.
"""

import logging
import re
import threading
import time
import urllib.parse
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app.core.config import settings
from app.senders.base import FatalSendError, SendError, SenderStatus

logger = logging.getLogger(__name__)

WHATSAPP_BASE_URL = "https://web.whatsapp.com"
MESSAGE_BOX_TIMEOUT_SECONDS = 20
SEND_CONFIRM_TIMEOUT_SECONDS = 10

# Every WhatsApp Web selector lives here. Prefer aria-label / data-* over
# CSS classes; outgoing messages have no stable attribute, hence the class.
CHAT_LIST_XPATH = "//div[@aria-label='Chat list']"
MESSAGE_BOX_XPATH = "//div[@data-testid='conversation-compose-box-input']"
CONTINUE_TO_CHAT_XPATH = "//a[contains(text(), 'Continue to Chat')]"
OUTGOING_MESSAGE_XPATH = "//div[contains(@class, 'message-out')]"
# Inside an outgoing message: a tick means it left the phone ("msg-time",
# the clock, means it is still pending).
SENT_TICK_XPATH = (
    ".//span[@data-icon='msg-check' or @data-icon='msg-dblcheck' or @data-icon='msg-dblcheck-ack']"
)

# Where Chrome keeps a person's everyday profiles (Windows, macOS, Linux).
MAIN_CHROME_PROFILE_MARKERS = (
    ("google", "chrome", "user data"),
    ("google", "chrome beta", "user data"),
    ("chromium", "user data"),
    ("application support", "google", "chrome"),
    ("application support", "chromium"),
    (".config", "google-chrome"),
    (".config", "chromium"),
)

DISCONNECTED = SenderStatus("disconnected", "Not connected. Click Connect to open WhatsApp Web.")
STARTING = SenderStatus("starting", "Opening WhatsApp Web…")
AWAITING_QR = SenderStatus(
    "awaiting_qr",
    "Waiting for WhatsApp Web. If a QR code is shown, scan it with WhatsApp on your phone.",
)
CONNECTED = SenderStatus("connected", "Connected to WhatsApp Web")
BROWSER_CLOSED = SenderStatus(
    "disconnected", "The WhatsApp Web browser was closed. Click Connect to reopen it."
)
LAUNCH_FAILED = SenderStatus(
    "error",
    "Could not start Chrome. Check that Google Chrome is installed and that the "
    "configured Chrome profile is not open in another Chrome window.",
)


class SeleniumWhatsAppSender:
    """
    Concurrency model:

    - `_browser_lock` (re-entrant) is held for every complete browser
      interaction: opening the browser, a whole send, disconnecting, and
      refreshing the status. The WebDriver is never used without it, and
      no interaction holds it for longer than one of those operations.
    - `_connect_lock` only guards "is a connect attempt already running?
      if not, start one". It is never held while waiting for
      `_browser_lock`, so the two locks cannot deadlock.
    - `_status` is replaced as a whole (a single reference assignment),
      so `status()` can return it without waiting while the browser is busy.
    """

    def __init__(self) -> None:
        self._driver: webdriver.Chrome | None = None
        self._browser_lock = threading.RLock()
        self._connect_lock = threading.Lock()
        self._connect_thread: threading.Thread | None = None
        self._status: SenderStatus = DISCONNECTED

    # --- Connection lifecycle -----------------------------------------------

    def connect(self) -> None:
        """Open WhatsApp Web in the background; returns immediately.

        Reuses an attempt already in progress. A dead browser is replaced.
        Login (QR scan) is detected by later `status()` calls.
        """
        with self._connect_lock:
            if self._connect_thread is not None and self._connect_thread.is_alive():
                return
            if not self._status.connected:
                self._status = STARTING
            self._connect_thread = threading.Thread(
                target=self._connect_worker, name="whatsapp-connect", daemon=True
            )
            self._connect_thread.start()

    def _connect_worker(self) -> None:
        try:
            with self._browser_lock:
                if self._driver is not None and not self._session_is_alive():
                    self._discard_driver()
                if self._driver is None:
                    self._status = STARTING
                    self._driver = self._launch_browser()
                self._refresh_status_locked()
        except Exception:  # noqa: BLE001 - a background thread must never die silently
            logger.exception("Could not open WhatsApp Web")
            with self._browser_lock:
                self._discard_driver()
                self._status = LAUNCH_FAILED

    def _launch_browser(self) -> webdriver.Chrome:
        profile = settings.chrome_profile_path
        if looks_like_main_chrome_profile(profile):
            logger.warning(
                "CHROME_PROFILE_PATH looks like your everyday Chrome profile. "
                "Automation gets access to all its cookies and fails while Chrome "
                "is open. Use a dedicated folder (leave it empty for the default)."
            )
        options = webdriver.ChromeOptions()
        options.add_argument(f"user-data-dir={profile}")
        if settings.whatsapp_headless:
            options.add_argument("--headless=new")
        options.add_argument("--start-maximized")

        driver = webdriver.Chrome(options=options)
        try:
            driver.get(WHATSAPP_BASE_URL)
        except Exception:
            driver.quit()
            raise
        return driver

    def disconnect(self) -> None:
        """Close the browser. The WhatsApp login is kept in the Chrome profile."""
        with self._browser_lock:
            self._discard_driver()
            self._status = DISCONNECTED

    def status(self) -> SenderStatus:
        """Current state. Never waits: while another browser operation is in
        progress, returns the state that operation last recorded."""
        if self._browser_lock.acquire(blocking=False):
            try:
                self._refresh_status_locked()
            finally:
                self._browser_lock.release()
        return self._status

    def _refresh_status_locked(self) -> None:
        """Re-derive the state from the browser. Caller holds `_browser_lock`.

        With no browser, the state is left as is: it was set explicitly
        (disconnected, starting, or a launch error the user should see).
        """
        if self._driver is None:
            return
        if not self._session_is_alive():
            self._discard_driver()
            self._status = BROWSER_CLOSED
            return
        self._status = CONNECTED if self._chat_list_is_present() else AWAITING_QR

    def _chat_list_is_present(self) -> bool:
        if self._driver is None:
            return False
        try:
            # The chat list pane only exists once you're past the QR screen.
            self._driver.find_element(By.XPATH, CHAT_LIST_XPATH)
            return True
        except Exception:  # noqa: BLE001
            return False

    def _session_is_alive(self) -> bool:
        """True if the browser still responds to WebDriver commands."""
        if self._driver is None:
            return False
        try:
            _ = self._driver.window_handles  # cheap round-trip to the browser
            return True
        except Exception:  # noqa: BLE001 - any failure means the session is gone
            return False

    def _discard_driver(self) -> None:
        """Forget the current browser, closing it if it still responds."""
        driver, self._driver = self._driver, None
        if driver is None:
            return
        try:
            driver.quit()
        except Exception:  # noqa: BLE001 - the browser is already gone
            logger.debug("Browser was already closed when discarding the driver")

    # --- Sending --------------------------------------------------------------

    def send(self, phone: str, message: str) -> bool:
        """Open a chat via the click-to-chat deep link and send `message`.

        Any unexpected browser error is classified by whether the browser
        session is still alive: if it is, only this contact failed
        (`SendError`); if not, nobody else can be reached (`FatalSendError`).
        """
        with self._browser_lock:
            if self._driver is None:
                raise FatalSendError("WhatsApp session not started")

            try:
                confirmed = self._send_via_deep_link(phone, message)
            except SendError:
                raise
            except Exception as exc:  # noqa: BLE001 - classified below, never escapes raw
                if self._session_is_alive():
                    raise SendError(f"Could not send message to {phone}") from exc
                self._discard_driver()
                self._status = BROWSER_CLOSED
                raise FatalSendError(
                    "WhatsApp browser session was lost (was the browser closed?)"
                ) from exc
            self._status = CONNECTED
            return confirmed

    def _send_via_deep_link(self, phone: str, message: str) -> bool:
        if self._driver is None:
            raise FatalSendError("WhatsApp session not started")

        self._driver.get(deep_link(phone, message))

        self._dismiss_continue_to_chat_popup()

        try:
            message_box = WebDriverWait(self._driver, MESSAGE_BOX_TIMEOUT_SECONDS).until(
                EC.presence_of_element_located((By.XPATH, MESSAGE_BOX_XPATH))
            )
        except TimeoutException as exc:
            raise SendError(
                f"Could not open chat for {phone} (invalid number, or not on WhatsApp)"
            ) from exc

        time.sleep(1)  # let the pre-filled text box settle before sending
        outgoing_before = len(self._driver.find_elements(By.XPATH, OUTGOING_MESSAGE_XPATH))
        message_box.send_keys(Keys.ENTER)
        confirmed = self._wait_for_sent_tick(outgoing_before)
        time.sleep(settings.message_delay_seconds)
        return confirmed

    def _wait_for_sent_tick(self, outgoing_before: int) -> bool:
        """Best effort: True once a *new* outgoing message shows a tick.

        Counting messages first avoids mistaking an older message in the
        chat for this one. Any problem (timeout, changed page, selector no
        longer matching) means "unconfirmed", never a failed send.
        """
        driver = self._driver
        if driver is None:
            return False

        def newest_is_ticked(_: object) -> bool:
            messages = driver.find_elements(By.XPATH, OUTGOING_MESSAGE_XPATH)
            if len(messages) <= outgoing_before:
                return False
            return bool(messages[-1].find_elements(By.XPATH, SENT_TICK_XPATH))

        try:
            WebDriverWait(driver, SEND_CONFIRM_TIMEOUT_SECONDS).until(newest_is_ticked)
        except Exception:  # noqa: BLE001 - best effort: unconfirmed, never a failure
            logger.debug("Send could not be confirmed", exc_info=True)
            return False
        return True

    def _dismiss_continue_to_chat_popup(self) -> None:
        """
        For numbers that aren't already in your device's contacts, WhatsApp
        Web shows a "Continue to Chat" confirmation button before opening
        the conversation. Click it if it appears; do nothing if it doesn't
        (e.g. the number IS a saved contact, so the chat opens directly).
        """
        if self._driver is None:
            return
        try:
            continue_button = WebDriverWait(self._driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, CONTINUE_TO_CHAT_XPATH))
            )
            continue_button.click()
        except Exception:  # noqa: BLE001 - popup didn't appear, that's fine
            pass


def looks_like_main_chrome_profile(path: str | Path) -> bool:
    """True if `path` is, or is inside, a browser's everyday Chrome profile folder."""
    parts = [part.lower() for part in re.split(r"[\\/]+", str(path)) if part]
    for marker in MAIN_CHROME_PROFILE_MARKERS:
        size = len(marker)
        if any(tuple(parts[i : i + size]) == marker for i in range(len(parts) - size + 1)):
            return True
    return False


def deep_link(phone: str, message: str) -> str:
    """The click-to-chat URL. The phone goes in as digits only: a "+" in a
    query string is decoded as a space."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    query = urllib.parse.urlencode({"phone": digits, "text": message}, quote_via=urllib.parse.quote)
    return f"{WHATSAPP_BASE_URL}/send?{query}"
