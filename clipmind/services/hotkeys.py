"""Hotkey service for global keyboard shortcuts."""

import logging
import threading
from typing import Callable, List, Optional

from ..config import HOTKEY_CAPTURE, HOTKEY_TOGGLE

logger = logging.getLogger(__name__)


class HotkeyService:
    """Service for managing global hotkeys."""
    
    def __init__(self) -> None:
        """Initialize hotkey service."""
        self._keyboard_available = True
        self._registered_hotkeys: List[str] = []
        self._hotkey_thread: Optional[threading.Thread] = None
        
        try:
            import keyboard
            self._keyboard = keyboard
        except ImportError:
            self._keyboard_available = False
            logger.warning("keyboard library not available - hotkeys disabled")
    
    def register_hotkeys(self, toggle_callback: Callable[[], None], 
                        capture_callback: Callable[[], None]) -> List[str]:
        """Register global hotkeys and return list of successfully registered keys."""
        if not self._keyboard_available:
            logger.warning("Cannot register hotkeys - keyboard library not available")
            return []
        
        registered = []
        
        # Register toggle hotkey
        try:
            self._keyboard.add_hotkey(HOTKEY_TOGGLE, toggle_callback)
            registered.append(HOTKEY_TOGGLE)
            logger.info(f"Registered hotkey: {HOTKEY_TOGGLE}")
        except Exception as e:
            logger.error(f"Failed to register toggle hotkey {HOTKEY_TOGGLE}: {e}")
        
        # Register capture hotkey
        try:
            self._keyboard.add_hotkey(HOTKEY_CAPTURE, capture_callback)
            registered.append(HOTKEY_CAPTURE)
            logger.info(f"Registered hotkey: {HOTKEY_CAPTURE}")
        except Exception as e:
            logger.error(f"Failed to register capture hotkey {HOTKEY_CAPTURE}: {e}")
            logger.info("Tip: Ctrl+Win+C may be reserved by Windows Color Filters")
        
        self._registered_hotkeys = registered
        
        # Start keyboard listener thread
        if registered:
            try:
                self._hotkey_thread = threading.Thread(
                    target=self._keyboard.wait, daemon=True
                )
                self._hotkey_thread.start()
                logger.info("Hotkey listener thread started")
            except Exception as e:
                logger.error(f"Failed to start hotkey listener: {e}")
                self._registered_hotkeys = []
                return []
        
        return registered
    
    def get_registered_hotkeys(self) -> List[str]:
        """Get list of successfully registered hotkeys."""
        return self._registered_hotkeys.copy()
    
    def is_available(self) -> bool:
        """Check if hotkey service is available."""
        return self._keyboard_available
    
    def cleanup(self) -> None:
        """Clean up hotkey registrations."""
        if self._keyboard_available and self._registered_hotkeys:
            try:
                self._keyboard.unhook_all_hotkeys()
                logger.info("Unregistered all hotkeys")
            except Exception as e:
                logger.error(f"Failed to cleanup hotkeys: {e}")
        
        self._registered_hotkeys = []