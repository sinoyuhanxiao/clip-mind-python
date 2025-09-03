"""Utility functions for ClipMind."""

import ctypes
import datetime
import os
import sys
from typing import Optional

from .config import APP_NAME, IS_WINDOWS


def is_admin() -> bool:
    """Check if the current process is running with administrator privileges."""
    if not IS_WINDOWS:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_foreground_app() -> str:
    """Get the name of the currently active application (best effort)."""
    if not IS_WINDOWS:
        return ""
    
    try:
        import psutil
        import win32gui
        import win32process
        
        hwnd = win32gui.GetForegroundWindow()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        process = psutil.Process(pid)
        return process.name()
    except Exception:
        return ""


def ensure_startup(enabled: bool) -> None:
    """Register or unregister the application for Windows startup."""
    if not IS_WINDOWS:
        return
        
    try:
        import winreg
        
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS
        ) as key:
            if enabled:
                exe = sys.executable.replace('"', '')
                script = os.path.abspath(sys.argv[0]).replace('"', '')
                cmd = f'"{exe}" "{script}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except Exception as e:
        print(f"Startup registration error: {e}")


def human_timestamp(iso_string: str) -> str:
    """Convert ISO timestamp string to human-readable format."""
    try:
        dt = datetime.datetime.fromisoformat(iso_string)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return iso_string


def get_current_timestamp() -> str:
    """Get current timestamp in ISO format."""
    return datetime.datetime.now().isoformat(timespec="seconds")