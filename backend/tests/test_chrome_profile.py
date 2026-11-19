"""A9: automation uses a dedicated Chrome profile, never the user's own."""

import logging
import subprocess
from pathlib import Path

import pytest

from app.core.config import BACKEND_DIR, DEFAULT_CHROME_PROFILE_DIR, Settings, settings
from app.senders import selenium_whatsapp
from app.senders.selenium_whatsapp import SeleniumWhatsAppSender, looks_like_main_chrome_profile


@pytest.mark.parametrize(
    "path",
    [
        r"C:\Users\ama\AppData\Local\Google\Chrome\User Data",
        r"C:\Users\ama\AppData\Local\Google\Chrome\User Data\Default",
        r"C:\Users\ama\AppData\Local\Google\Chrome Beta\User Data",
        r"C:\Users\ama\AppData\Local\Chromium\User Data",
        "/Users/ama/Library/Application Support/Google/Chrome",
        "/Users/ama/Library/Application Support/Google/Chrome/Profile 1",
        "/home/ama/.config/google-chrome",
        "/home/ama/.config/chromium/Default",
    ],
)
def test_main_chrome_profiles_are_detected(path):
    assert looks_like_main_chrome_profile(path)


@pytest.mark.parametrize(
    "path",
    [
        DEFAULT_CHROME_PROFILE_DIR,
        r"C:\BroadcastFlow\chrome-profile",
        r"D:\automation\Chrome\profile",
        "/home/ama/broadcastflow/.chrome-profile",
        "/home/ama/my-chrome/user data",
        "/home/ama/.config/broadcastflow-chrome",
    ],
)
def test_dedicated_folders_are_not_flagged(path):
    assert not looks_like_main_chrome_profile(path)


def test_default_profile_is_dedicated_folder_in_backend():
    assert Settings(_env_file=None).chrome_profile_path == BACKEND_DIR / ".chrome-profile"


def test_default_profile_folder_is_gitignored():
    result = subprocess.run(
        ["git", "check-ignore", "-q", str(DEFAULT_CHROME_PROFILE_DIR / "Default" / "Cookies")],
        cwd=BACKEND_DIR,
    )
    assert result.returncode == 0


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_profile_path_means_default(value):
    assert Settings(_env_file=None, chrome_profile_path=value).chrome_profile_path == (
        DEFAULT_CHROME_PROFILE_DIR
    )


def test_relative_profile_path_is_anchored_to_backend():
    loaded = Settings(_env_file=None, chrome_profile_path="profiles/wa")
    assert loaded.chrome_profile_path == BACKEND_DIR / "profiles" / "wa"


def test_absolute_profile_path_is_kept(tmp_path):
    assert (
        Settings(_env_file=None, chrome_profile_path=str(tmp_path)).chrome_profile_path == tmp_path
    )


class _FakeChrome:
    def __init__(self, options):
        self.arguments = options.arguments

    def get(self, url: str) -> None:
        pass


@pytest.fixture
def launched(monkeypatch):
    """Run `_launch_browser` against a fake Chrome; return its arguments."""
    monkeypatch.setattr(selenium_whatsapp.webdriver, "Chrome", _FakeChrome)

    def launch(profile: Path) -> list[str]:
        monkeypatch.setattr(settings, "chrome_profile_path", profile)
        return SeleniumWhatsAppSender()._launch_browser().arguments

    return launch


def test_launch_uses_the_configured_profile(launched, caplog):
    with caplog.at_level(logging.WARNING):
        arguments = launched(DEFAULT_CHROME_PROFILE_DIR)

    assert f"user-data-dir={DEFAULT_CHROME_PROFILE_DIR}" in arguments
    assert "everyday Chrome profile" not in caplog.text


def test_launch_warns_about_main_chrome_profile(launched, caplog):
    main = Path(r"C:\Users\ama\AppData\Local\Google\Chrome\User Data")
    with caplog.at_level(logging.WARNING, logger="app.senders.selenium_whatsapp"):
        launched(main)

    assert "everyday Chrome profile" in caplog.text
