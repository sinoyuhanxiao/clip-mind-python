"""Configuration constants and settings for ClipMind."""

import os
import platform
from typing import Final

# Application constants
APP_NAME: Final[str] = "ClipMind"
VERSION: Final[str] = "1.0.0"
IS_WINDOWS: Final[bool] = platform.system().lower() == "windows"

# Application states
STATE_IDLE: Final[str] = "IDLE"
STATE_CAPTURING: Final[str] = "CAPTURING"
STATE_REVIEWING: Final[str] = "REVIEWING"

# Global hotkeys
HOTKEY_TOGGLE: Final[str] = "ctrl+alt+a"
HOTKEY_CAPTURE: Final[str] = "ctrl+windows+c"

# UI dimensions
DOCK_WIDTH: Final[int] = 320
DOCK_HEIGHT: Final[int] = 480


def get_appdata_dir() -> str:
    """Get the application data directory, creating it if necessary."""
    base = os.environ.get("APPDATA", os.path.expanduser("~"))
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def get_db_path() -> str:
    """Get the SQLite database file path."""
    return os.path.join(get_appdata_dir(), "clipmind.db")


def get_icon_cache_path() -> str:
    """Get the system tray icon cache file path."""
    return os.path.join(get_appdata_dir(), "tray_icon.png")