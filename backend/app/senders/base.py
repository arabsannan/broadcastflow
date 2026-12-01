"""
The contract every message sender implements.

The campaign service talks only to `MessageSender`, never to a concrete
implementation, so the same campaign logic runs against real WhatsApp
Web (Selenium), the dry-run simulator, or a test fake. Nothing in this
module may import Selenium.
"""

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

SenderState = Literal["disconnected", "starting", "awaiting_qr", "connected", "error"]


@dataclass(frozen=True)
class SenderStatus:
    """Connection state plus a short, user-facing explanation."""

    state: SenderState
    message: str

    @property
    def connected(self) -> bool:
        return self.state == "connected"


class SendError(Exception):
    """A message could not be delivered to one contact.

    Raised by `MessageSender.send`. Senders must translate their own
    library-specific failures into this exception (or `FatalSendError`)
    rather than letting them escape. The campaign records the failure
    and continues with the next contact.
    """


class FatalSendError(SendError):
    """The sender cannot send to anyone (e.g. session not started or lost).

    The campaign must stop immediately: retrying the remaining contacts
    would only fail the same way.
    """


@runtime_checkable
class MessageSender(Protocol):
    def connect(self) -> None:
        """Begin connecting, without blocking the caller.

        Safe to call repeatedly: an attempt already in progress is reused.
        Progress and the outcome are reported by `status()`.
        """
        ...

    def disconnect(self) -> None:
        """Close the session. `send` will fail until `connect` is called again."""
        ...

    def status(self) -> SenderStatus:
        """Current connection state. Must never block for long."""
        ...

    def send(self, phone: str, message: str) -> bool:
        """Send `message` to `phone` (E.164).

        Returns True if the sender confirmed the message left (e.g. WhatsApp
        showed a tick), False if it was sent but couldn't be confirmed.
        Raises `SendError` if this contact failed, or `FatalSendError` if
        the sender can no longer send at all. Must not raise anything else.
        """
        ...
