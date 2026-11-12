"""
The contract every message sender implements.

The campaign service talks only to `MessageSender`, never to a concrete
implementation, so the same campaign logic runs against real WhatsApp
Web (Selenium), the dry-run simulator, or a test fake. Nothing in this
module may import Selenium.
"""

from typing import Protocol, runtime_checkable


class SendError(Exception):
    """A message could not be delivered to one contact.

    Raised by `MessageSender.send`. Senders must translate their own
    library-specific failures into this exception rather than letting
    them escape.
    """


@runtime_checkable
class MessageSender(Protocol):
    def connect(self) -> bool:
        """Start (or reuse) the sending session.

        Returns True once the session is ready to send, False if it is
        not ready yet (e.g. still waiting for a WhatsApp QR scan).
        """
        ...

    def is_connected(self) -> bool:
        """True if `send` can currently be called."""
        ...

    def send(self, phone: str, message: str) -> None:
        """Send `message` to `phone` (E.164). Raises `SendError` on failure."""
        ...
