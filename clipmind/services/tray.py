"""System tray service for ClipMind."""

import logging
import os
import threading
from typing import Callable, Optional

from PIL import Image, ImageDraw

from ..config import APP_NAME, VERSION, get_icon_cache_path, IS_WINDOWS

logger = logging.getLogger(__name__)


class TrayService:
    """Service for managing system tray icon and menu."""
    
    def __init__(self) -> None:
        """Initialize tray service."""
        self._pystray_available = True
        self._tray_icon: Optional[object] = None
        self._tray_thread: Optional[threading.Thread] = None
        
        try:
            import pystray
            self._pystray = pystray
        except ImportError:
            self._pystray_available = False
            logger.warning("pystray not available - system tray disabled")
    
    def start(self, show_callback: Callable[[], None], review_callback: Callable[[], None],
              toggle_callback: Callable[[], None], settings_callback: Callable[[], None],
              exit_callback: Callable[[], None]) -> bool:
        """Start system tray with menu callbacks."""
        if not self._pystray_available:
            logger.warning("Cannot start tray - pystray not available")
            return False
        
        # Check for display on non-Windows systems
        if not IS_WINDOWS:
            display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
            if not display:
                logger.warning("Cannot start tray - no display available (WSL/headless)")
                return False
        
        # Create tray icon
        icon_path = get_icon_cache_path()
        if not os.path.exists(icon_path):
            self._create_icon(icon_path)
        
        try:
            image = Image.open(icon_path)
        except Exception as e:
            logger.error(f"Failed to load tray icon: {e}")
            return False
        
        # Create menu
        try:
            menu = self._pystray.Menu(
                self._pystray.MenuItem(f"{APP_NAME} (v{VERSION})", lambda _i, _j: None, enabled=False),
                self._pystray.MenuItem("Show/Hide Dock", lambda _i, _j: show_callback()),
                self._pystray.MenuItem("Open Review", lambda _i, _j: review_callback()),
                self._pystray.MenuItem("Start/Stop Capture", lambda _i, _j: toggle_callback()),
                self._pystray.MenuItem("Settings", lambda _i, _j: settings_callback()),
                self._pystray.MenuItem("Exit", lambda _i, _j: exit_callback()),
            )
            
            self._tray_icon = self._pystray.Icon(APP_NAME, image, APP_NAME, menu)
        except Exception as e:
            logger.error(f"Failed to create tray icon: {e}")
            return False
        
        # Start tray in separate thread
        def tray_runner() -> None:
            try:
                if self._tray_icon:
                    self._tray_icon.run()
            except AssertionError as e:
                logger.warning(f"System tray unavailable (no tray manager): {e}")
            except Exception as e:
                logger.error(f"Tray error: {e}")
        
        self._tray_thread = threading.Thread(target=tray_runner, daemon=True)
        self._tray_thread.start()
        logger.info("System tray started")
        return True
    
    def stop(self) -> None:
        """Stop system tray."""
        if self._tray_icon:
            try:
                self._tray_icon.stop()
                logger.info("System tray stopped")
            except Exception as e:
                logger.error(f"Failed to stop tray: {e}")
        
        self._tray_icon = None
        self._tray_thread = None
    
    def is_available(self) -> bool:
        """Check if tray service is available."""
        return self._pystray_available
    
    def _create_icon(self, path: str) -> None:
        """Create a simple tray icon."""
        try:
            # Create 64x64 icon with "CM" text
            img = Image.new("RGBA", (64, 64), (20, 20, 24, 255))
            draw = ImageDraw.Draw(img)
            
            # Draw circle outline
            draw.ellipse((2, 2, 62, 62), outline=(180, 180, 255, 255), width=3)
            
            # Draw "CM" text
            draw.text((12, 20), "CM", fill=(220, 220, 255, 255))
            
            img.save(path)
            logger.info(f"Created tray icon: {path}")
        except Exception as e:
            logger.error(f"Failed to create tray icon: {e}")