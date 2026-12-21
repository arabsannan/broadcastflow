"""C10: settings load from backend/.env wherever the app starts, and bad values fail fast."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import ENV_FILE, Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

ENV_VARS = [
    "APP_MODE",
    "SENDER",
    "DRY_RUN_FAILURE_RATE",
    "MAX_UPLOAD_BYTES",
    "MAX_CONTACTS",
    "CHROME_PROFILE_PATH",
    "WHATSAPP_HEADLESS",
    "MESSAGE_DELAY_SECONDS",
    "FRONTEND_ORIGIN",
    "ALLOWED_HOSTS",
    "ALLOW_REMOTE",
    "DB_PATH",
    "LOG_LEVEL",
]


@pytest.fixture
def clean_env(monkeypatch):
    """Isolate a test from the developer's environment variables."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_env_file_is_anchored_to_backend_folder():
    assert ENV_FILE.is_absolute()
    assert ENV_FILE == BACKEND_DIR / ".env"
    assert Settings.model_config["env_file"] == ENV_FILE


def test_env_file_path_does_not_depend_on_working_directory():
    """Starting from the repo root must still point at backend/.env."""
    code = "from app.core.config import ENV_FILE; print(ENV_FILE)"
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env={**_minimal_env(), "PYTHONPATH": str(BACKEND_DIR)},
    )
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == BACKEND_DIR / ".env"


def test_values_are_read_from_the_env_file(tmp_path, clean_env):
    env_file = tmp_path / ".env"
    env_file.write_text("SENDER=dry_run\nMAX_CONTACTS=10\n", encoding="utf-8")

    loaded = Settings(_env_file=env_file)

    assert loaded.sender == "dry_run"
    assert loaded.max_contacts == 10


def test_defaults_are_valid(clean_env):
    defaults = Settings(_env_file=None)

    assert defaults.sender == "selenium"
    assert defaults.message_delay_seconds == 3.0
    assert defaults.dry_run_failure_rate == 0.0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("message_delay_seconds", 0.5),
        ("message_delay_seconds", 0),
        ("message_delay_seconds", -1),
        ("max_upload_bytes", 0),
        ("max_contacts", 0),
        ("max_contacts", -5),
        ("dry_run_failure_rate", -0.1),
        ("dry_run_failure_rate", 1.5),
        ("sender", "whatsapp_api"),
        ("whatsapp_headless", "sometimes"),
    ],
)
def test_invalid_values_are_rejected(clean_env, field, value):
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **{field: value})

    assert field in str(exc_info.value)


def test_minimum_delay_is_allowed(clean_env):
    assert Settings(_env_file=None, message_delay_seconds=1.0).message_delay_seconds == 1.0


def test_invalid_env_value_stops_startup_with_clear_message():
    """A bad value in the environment fails at import, naming the setting."""
    code = "import app.main"
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=BACKEND_DIR,
        env={**_minimal_env(), "MESSAGE_DELAY_SECONDS": "0.2"},
    )
    assert result.returncode != 0
    assert "message_delay_seconds" in result.stderr
    assert "greater than or equal to 1" in result.stderr


def _minimal_env() -> dict[str, str]:
    """The parent environment without any BroadcastFlow settings."""
    return {k: v for k, v in os.environ.items() if k.upper() not in ENV_VARS}
