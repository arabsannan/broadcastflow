"""C8: useful logs without personal data."""

import io
import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import (
    APP_LOGGER,
    RedactingFormatter,
    configure_logging,
    log_startup_configuration,
    mask_phone,
    redact,
)
from app.models.schemas import Contact
from app.senders import FatalSendError, SendError
from app.services import campaign_runner, campaign_service, import_service
from tests.helpers import connected_sender, make_client
from tests.test_campaign_flow import RecordingSender

AMA = "+233241234567"
KOFI = "+233201234567"
SECRET_TEXT = "Your PIN is 4821, Ama"


@pytest.mark.parametrize(
    ("phone", "masked"),
    [("+233241234567", "+23324****567"), ("+14155552671", "+14155****671"), ("+1234", "+1***")],
)
def test_mask_phone(phone, masked):
    assert mask_phone(phone) == masked


def test_redact_masks_numbers_and_whatsapp_text_parameters():
    line = (
        "Could not open chat for +233241234567 "
        "(https://web.whatsapp.com/send?phone=233241234567&text=Your%20PIN%20is%204821)"
    )

    redacted = redact(line)

    assert "233241234567" not in redacted
    assert "PIN" not in redacted
    assert "+23324****567" in redacted and "text=[redacted]" in redacted


def test_formatter_redacts_exception_tracebacks():
    formatter = RedactingFormatter("%(message)s")
    try:
        raise RuntimeError("navigate to https://x/send?phone=233241234567&text=secret")
    except RuntimeError:
        record = logging.LogRecord("app", logging.ERROR, "", 0, "failed", None, None)
        import sys

        record.exc_info = sys.exc_info()

    output = formatter.format(record)

    assert "233241234567" not in output and "secret" not in output
    assert "RuntimeError" in output  # the diagnosis is kept


def test_configure_logging_is_idempotent_and_uses_the_level():
    configure_logging("WARNING")
    configure_logging("WARNING")

    logger = logging.getLogger(APP_LOGGER)
    ours = [h for h in logger.handlers if getattr(h, "_broadcastflow", False)]
    assert len(ours) == 1
    assert logger.level == logging.WARNING
    configure_logging("INFO")


@pytest.mark.parametrize(("value", "level"), [("debug", "DEBUG"), (" Warning ", "WARNING")])
def test_log_level_setting_is_case_insensitive(value, level):
    assert Settings(_env_file=None, log_level=value).log_level == level


def test_invalid_log_level_is_refused():
    with pytest.raises(ValidationError, match="log_level"):
        Settings(_env_file=None, log_level="LOUD")


def test_startup_configuration_is_logged_without_paths(caplog):
    settings = Settings(_env_file=None, chrome_profile_path="C:/Users/ama/secret-profile")

    with caplog.at_level(logging.INFO, logger=APP_LOGGER):
        log_startup_configuration(settings)

    assert "sender=selenium" in caplog.text and "delay=3.0s" in caplog.text
    assert "secret-profile" not in caplog.text


def test_startup_logs_on_app_start(caplog):
    with caplog.at_level(logging.INFO, logger=APP_LOGGER), make_client():
        pass

    assert "Starting: mode=local sender=" in caplog.text


def _handler_output() -> tuple[logging.Handler, io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(RedactingFormatter("%(levelname)s %(name)s: %(message)s"))
    return handler, stream


def test_a_failed_campaign_can_be_diagnosed_from_logs_without_personal_data():
    contacts = [
        Contact(name="Ama", phone=AMA, valid=True),
        Contact(name="Kofi", phone=KOFI, valid=True),
    ]
    import_id = import_service.save_import("c.csv", contacts)
    campaign = campaign_service.create_campaign(import_id, SECRET_TEXT, connected_sender())
    sender = RecordingSender(
        {
            AMA: SendError(f"Could not open chat for {AMA} (not on WhatsApp)"),
            KOFI: FatalSendError("WhatsApp browser session was lost"),
        }
    )
    handler, stream = _handler_output()
    logger = logging.getLogger(APP_LOGGER)
    logger.addHandler(handler)
    try:
        campaign_runner.run_campaign(campaign.id, sender)
    finally:
        logger.removeHandler(handler)

    output = stream.getvalue()
    # Diagnosable: the status changes, the per-contact failure and the stop reason.
    assert f"Campaign {campaign.id}: pending -> running" in output
    assert "send to +23324****567 failed: Could not open chat for +23324****567" in output
    assert "stopped: WhatsApp browser session was lost" in output
    assert f"Campaign {campaign.id}: running -> failed" in output
    # No personal data.
    assert AMA not in output and KOFI not in output
    assert "PIN" not in output and "Ama" not in output


@pytest.mark.parametrize(
    "line",
    [
        "Campaign 1234abcd-1234-5678-9012-123456789012: pending -> running",
        "Campaign 9b1f0c2e-7a41-4d55-8e8e-0123456789ab: running -> failed",
        "Recovered import-id-7654321-x and abc1234567def",
    ],
)
def test_redaction_leaves_ids_intact(line):
    """Regression: digit runs inside UUIDs were masked, corrupting campaign ids."""
    assert redact(line) == line
