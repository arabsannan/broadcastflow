"""
Logging setup (roadmap C8).

The app logs to the `app` logger hierarchy at `LOG_LEVEL`. Phone numbers
and message text are personal data, so:

- code logs numbers only through `mask_phone()`, and never logs message text;
- as a safety net, the formatter masks anything that looks like a phone
  number and redacts WhatsApp `text=` URL parameters in the final output,
  including exception tracebacks (Selenium errors can quote the deep link).
"""

import logging
import re

from app.core.config import Settings

APP_LOGGER = "app"
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

# +233241234567, 233241234567, %2B233241234567 (URL-encoded +), 7-15 digits.
# Digit runs joined to letters, digits or "-" (e.g. inside a UUID) are ids,
# not phone numbers, and are left alone.
_PHONE_PATTERN = re.compile(r"(?<![\w-])(?:\+|%2B)?\d{7,15}(?![\w-])", re.IGNORECASE)
_TEXT_PARAMETER = re.compile(r"([?&]text=)[^&\s'\"]*", re.IGNORECASE)


def mask_phone(phone: str) -> str:
    """Keep enough to recognise a number, not enough to use it:
    `+233241234567` -> `+23324****567`."""
    if len(phone) <= 9:
        return phone[:2] + "*" * max(len(phone) - 2, 0)
    return phone[:6] + "****" + phone[-3:]


def redact(text: str) -> str:
    """Mask phone numbers and WhatsApp message text in free text."""
    text = _TEXT_PARAMETER.sub(r"\1[redacted]", text)
    return _PHONE_PATTERN.sub(lambda m: mask_phone(m.group(0)), text)


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def configure_logging(level: str) -> None:
    """Send `app.*` logs to stderr at `level`, redacted. Safe to call twice."""
    logger = logging.getLogger(APP_LOGGER)
    logger.setLevel(level)
    if not any(getattr(h, "_broadcastflow", False) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(RedactingFormatter(_FORMAT))
        handler._broadcastflow = True  # type: ignore[attr-defined]
        logger.addHandler(handler)


def log_startup_configuration(settings: Settings) -> None:
    """One line describing how the app is set up. Holds no secrets: there are
    none in Settings, and paths are reported as default or custom only."""
    logging.getLogger(f"{APP_LOGGER}.startup").info(
        "Starting: mode=%s sender=%s delay=%.1fs headless=%s allow_remote=%s hosts=%s "
        "max_upload=%dB max_contacts=%d log_level=%s",
        settings.app_mode,
        settings.sender,
        settings.message_delay_seconds,
        settings.whatsapp_headless,
        settings.allow_remote,
        ",".join(settings.allowed_hosts),
        settings.max_upload_bytes,
        settings.max_contacts,
        settings.log_level,
    )
