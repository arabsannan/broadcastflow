"""
Centralized app configuration.

Everything that varies between machines or environments (paths, delays,
feature flags) lives here and nowhere else, so no other module reaches
into `os.environ` directly.

Values come from environment variables first, then `backend/.env`. The
file path is anchored to the backend folder, so the same `.env` is used
whichever directory the server is started from. An invalid value stops
the app at startup with a validation error naming the setting.
"""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"

# Chrome user-data folder used only for automation, so the WhatsApp login
# persists without touching the user's own browser profile. Gitignored.
DEFAULT_CHROME_PROFILE_DIR = BACKEND_DIR / ".chrome-profile"

# SQLite database for imports, campaigns and recipients. Gitignored.
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "broadcastflow.db"

# Sending faster than this risks WhatsApp's spam detection.
MIN_MESSAGE_DELAY_SECONDS = 1.0

# The public demo (APP_MODE=demo) accepts at most this many contacts per file.
DEMO_MAX_CONTACTS = 50


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    # "local": the single-user tool on your own computer. "demo": the public
    # demo, which can never send a real message: the dry-run sender is forced,
    # files are capped at DEMO_MAX_CONTACTS and old data is deleted hourly.
    app_mode: Literal["local", "demo"] = "local"

    # "selenium" drives real WhatsApp Web; "dry_run" simulates sending
    # without a browser and never sends a real message.
    sender: Literal["selenium", "dry_run"] = "selenium"
    # Fraction (0–1) of simulated sends that fail in dry-run mode.
    dry_run_failure_rate: float = Field(default=0.0, ge=0.0, le=1.0)

    # Upload limits: protect memory and keep parsing fast.
    max_upload_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    max_contacts: int = Field(default=5000, gt=0)

    # Empty means the default dedicated folder; relative paths are resolved
    # against the backend folder.
    chrome_profile_path: Path = DEFAULT_CHROME_PROFILE_DIR
    whatsapp_headless: bool = False
    message_delay_seconds: float = Field(default=3.0, ge=MIN_MESSAGE_DELAY_SECONDS)
    frontend_origin: str = "http://localhost:5173"
    # Empty means the default; relative paths are resolved against the
    # backend folder.
    db_path: Path = DEFAULT_DB_PATH

    # Local network protection (see core/security.py). Host names the API
    # answers to; anything else is refused (DNS-rebinding protection).
    allowed_hosts: list[str] = Field(default=["localhost", "127.0.0.1", "::1"], min_length=1)
    # Accept connections that arrive on a non-loopback interface. Leave this
    # off: there is no authentication, so anyone who can reach the port could
    # send messages from your WhatsApp account.
    allow_remote: bool = False

    # Detail of the app's own logs. Numbers are masked and message text is
    # never logged, whatever the level.
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @model_validator(mode="after")
    def _apply_demo_mode(self) -> "Settings":
        """Demo mode overrides anything that could send real messages."""
        if self.app_mode != "demo":
            return self
        if "sender" in self.model_fields_set and self.sender != "dry_run":
            raise ValueError("APP_MODE=demo can't use SENDER=selenium: the demo never sends")
        self.sender = "dry_run"
        self.max_contacts = min(self.max_contacts, DEMO_MAX_CONTACTS)
        return self

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("chrome_profile_path", mode="before")
    @classmethod
    def _resolve_profile_path(cls, value: object) -> Path:
        return _backend_path(value, DEFAULT_CHROME_PROFILE_DIR)

    @field_validator("db_path", mode="before")
    @classmethod
    def _resolve_db_path(cls, value: object) -> Path:
        return _backend_path(value, DEFAULT_DB_PATH)

    @field_validator("frontend_origin")
    @classmethod
    def _check_origin(cls, value: str) -> str:
        """A single exact origin: scheme://host[:port], no wildcard or path."""
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("must be an origin like http://localhost:5173")
        if parts.path not in ("", "/") or parts.query or parts.fragment or "*" in value:
            raise ValueError("must be an origin only, without path or wildcard")
        return f"{parts.scheme}://{parts.netloc}"

    @field_validator("allowed_hosts")
    @classmethod
    def _check_hosts(cls, value: list[str]) -> list[str]:
        if any(not host.strip() or "*" in host for host in value):
            raise ValueError("host names must be non-empty and contain no wildcard")
        return [host.strip() for host in value]


def _backend_path(value: object, default: Path) -> Path:
    """Empty → `default`; relative → under the backend folder; `~` expanded."""
    text = str(value).strip() if value is not None else ""
    if not text:
        return default
    path = Path(text).expanduser()
    return path if path.is_absolute() else BACKEND_DIR / path


settings = Settings()
