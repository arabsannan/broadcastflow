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

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"

# Sending faster than this risks WhatsApp's spam detection.
MIN_MESSAGE_DELAY_SECONDS = 1.0


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    # "selenium" drives real WhatsApp Web; "dry_run" simulates sending
    # without a browser and never sends a real message.
    sender: Literal["selenium", "dry_run"] = "selenium"
    # Fraction (0–1) of simulated sends that fail in dry-run mode.
    dry_run_failure_rate: float = Field(default=0.0, ge=0.0, le=1.0)

    # Upload limits: protect memory and keep parsing fast.
    max_upload_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    max_contacts: int = Field(default=5000, gt=0)

    chrome_profile_path: str = ""
    whatsapp_headless: bool = False
    message_delay_seconds: float = Field(default=3.0, ge=MIN_MESSAGE_DELAY_SECONDS)
    frontend_origin: str = "http://localhost:5173"


settings = Settings()
