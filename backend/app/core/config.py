"""
Centralized app configuration.

Everything that varies between machines or environments (paths, delays,
feature flags) lives here and nowhere else, so no other module reaches
into `os.environ` directly.
"""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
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
    message_delay_seconds: float = 3.0
    frontend_origin: str = "http://localhost:5173"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
