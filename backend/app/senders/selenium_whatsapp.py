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

import threading
import time
import urllib.parse
from typing import Optional

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app.core.config import settings
from app.senders.base import FatalSendError, SendError

WHATSAPP_BASE_URL = "https://web.whatsapp.com"
LOGIN_TIMEOUT_SECONDS = 60
MESSAGE_BOX_TIMEOUT_SECONDS = 20


class SeleniumWhatsAppSender:
    """
    Thread safety: the WebDriver is not thread-safe, so every complete
    browser interaction (connect, a whole send, quit) runs while holding
    `_browser_lock`. It is re-entrant because `connect` calls `start` and
    `wait_for_login`, which are also public. `is_connected` never waits
    for the lock: while another operation holds it, it returns the last
    known state instead of blocking the caller (e.g. a status request).
    """

    def __init__(self) -> None:
        self._driver: Optional[webdriver.Chrome] = None
        self._browser_lock = threading.RLock()
        self._last_known_connected = False

    def connect(self) -> bool:
        """Launch the browser if needed and wait for the QR login."""
        with self._browser_lock:
            self.start()
            return self.wait_for_login()

    def start(self) -> None:
        """Open Chrome and navigate to WhatsApp Web. Idempotent."""
        with self._browser_lock:
            if self._driver is not None:
                return

            options = webdriver.ChromeOptions()
            if settings.chrome_profile_path:
                options.add_argument(f"user-data-dir={settings.chrome_profile_path}")
            if settings.whatsapp_headless:
                options.add_argument("--headless=new")
            options.add_argument("--start-maximized")

            self._driver = webdriver.Chrome(options=options)
            self._driver.get(WHATSAPP_BASE_URL)

    def is_connected(self) -> bool:
        """True once WhatsApp Web has finished loading a logged-in session.

        Never blocks: if another browser operation is in progress, returns
        the state observed by the most recent operation.
        """
        if not self._browser_lock.acquire(blocking=False):
            return self._last_known_connected
        try:
            self._last_known_connected = self._chat_list_is_present()
            return self._last_known_connected
        finally:
            self._browser_lock.release()

    def _chat_list_is_present(self) -> bool:
        if self._driver is None:
            return False
        try:
            # The chat list pane only exists once you're past the QR screen.
            self._driver.find_element(By.XPATH, "//div[@aria-label='Chat list']")
            return True
        except Exception:  # noqa: BLE001
            return False

    def wait_for_login(self, timeout: int = LOGIN_TIMEOUT_SECONDS) -> bool:
        """Block until the user has scanned the QR code, or timeout."""
        with self._browser_lock:
            if self._driver is None:
                self.start()
            try:
                WebDriverWait(self._driver, timeout).until(
                    EC.presence_of_element_located((By.XPATH, "//div[@aria-label='Chat list']"))
                )
                self._last_known_connected = True
            except Exception:  # noqa: BLE001
                self._last_known_connected = False
            return self._last_known_connected

    def send(self, phone: str, message: str) -> None:
        """Open a chat via the click-to-chat deep link and send `message`.

        Any unexpected browser error is classified by whether the browser
        session is still alive: if it is, only this contact failed
        (`SendError`); if not, nobody else can be reached (`FatalSendError`).
        """
        with self._browser_lock:
            if self._driver is None:
                raise FatalSendError("WhatsApp session not started")

            try:
                self._send_via_deep_link(phone, message)
            except SendError:
                raise
            except Exception as exc:  # noqa: BLE001 - classified below, never escapes raw
                if self._session_is_alive():
                    raise SendError(f"Could not send message to {phone}") from exc
                self._last_known_connected = False
                raise FatalSendError(
                    "WhatsApp browser session was lost (was the browser closed?)"
                ) from exc
            self._last_known_connected = True

    def _session_is_alive(self) -> bool:
        """True if the browser still responds to WebDriver commands."""
        if self._driver is None:
            return False
        try:
            self._driver.window_handles  # cheap round-trip to the browser
            return True
        except Exception:  # noqa: BLE001 - any failure means the session is gone
            return False

    def _send_via_deep_link(self, phone: str, message: str) -> None:
        if self._driver is None:
            raise FatalSendError("WhatsApp session not started")

        encoded_message = urllib.parse.quote(message)
        url = f"{WHATSAPP_BASE_URL}/send?phone={phone}&text={encoded_message}"
        self._driver.get(url)

        self._dismiss_continue_to_chat_popup()

        try:
            message_box = WebDriverWait(self._driver, MESSAGE_BOX_TIMEOUT_SECONDS).until(
                EC.presence_of_element_located(
                      (By.XPATH, "//div[@data-testid='conversation-compose-box-input']")
                )
            )
        except TimeoutException as exc:
            raise SendError(
                f"Could not open chat for {phone} (invalid number, or not on WhatsApp)"
            ) from exc

        time.sleep(1)  # let the pre-filled text box settle before sending
        message_box.send_keys(Keys.ENTER)
        time.sleep(settings.message_delay_seconds)

    def _dismiss_continue_to_chat_popup(self) -> None:
        """
        For numbers that aren't already in your device's contacts, WhatsApp
        Web shows a "Continue to Chat" confirmation button before opening
        the conversation. Click it if it appears; do nothing if it doesn't
        (e.g. the number IS a saved contact, so the chat opens directly).
        """
        try:
            continue_button = WebDriverWait(self._driver, 5).until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//a[contains(text(), 'Continue to Chat')]")
                )
            )
            continue_button.click()
        except Exception:  # noqa: BLE001 - popup didn't appear, that's fine
            pass

    def quit(self) -> None:
        with self._browser_lock:
            self._last_known_connected = False
            if self._driver is not None:
                self._driver.quit()
                self._driver = None