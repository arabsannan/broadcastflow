"""
A sender that simulates WhatsApp without a browser or any network access.

Used for local development without Chrome, automated tests, and the
public demo, where real messages must never be sent. It follows the
same rules as the real sender (it must be connected before it can
send) so the full campaign workflow behaves the same way.
"""

import random
import time

from app.senders.base import FatalSendError, SendError, SenderStatus

DRY_RUN_CONNECTED = SenderStatus("connected", "Connected (dry run: no real messages are sent)")
DRY_RUN_DISCONNECTED = SenderStatus("disconnected", "Not connected. Click Connect to start.")


class DryRunSender:
    def __init__(
        self,
        delay_seconds: float = 0.0,
        failure_rate: float = 0.0,
        rng: random.Random | None = None,
    ) -> None:
        if delay_seconds < 0:
            raise ValueError("delay_seconds must be >= 0")
        if not 0.0 <= failure_rate <= 1.0:
            raise ValueError("failure_rate must be between 0 and 1")

        self._delay_seconds = delay_seconds
        self._failure_rate = failure_rate
        self._rng = rng or random.Random()
        self._connected = False

    def connect(self) -> None:
        self._connected = True  # connects instantly; no QR scan to simulate

    def disconnect(self) -> None:
        self._connected = False

    def status(self) -> SenderStatus:
        return DRY_RUN_CONNECTED if self._connected else DRY_RUN_DISCONNECTED

    def send(self, phone: str, message: str) -> bool:
        if not self._connected:
            raise FatalSendError("WhatsApp session not started")

        if self._delay_seconds:
            time.sleep(self._delay_seconds)

        if self._rng.random() < self._failure_rate:
            raise SendError(f"Simulated delivery failure for {phone}")
        return True  # simulated sends are always "confirmed"
