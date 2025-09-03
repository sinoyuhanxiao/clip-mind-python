"""Clipboard service for reading clipboard content."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class ClipboardService:
    """Service for interacting with system clipboard."""
    
    def __init__(self) -> None:
        """Initialize clipboard service."""
        self._pyperclip_available = True
        try:
            import pyperclip
            self._pyperclip = pyperclip
        except ImportError:
            self._pyperclip_available = False
            logger.warning("pyperclip not available - clipboard functionality disabled")
    
    def read_text(self) -> Optional[str]:
        """Read text content from clipboard."""
        if not self._pyperclip_available:
            logger.warning("Cannot read clipboard - pyperclip not available")
            return None
        
        try:
            content = self._pyperclip.paste()
            return content if isinstance(content, str) else None
        except Exception as e:
            logger.error(f"Failed to read clipboard: {e}")
            return None
    
    def write_text(self, text: str) -> bool:
        """Write text content to clipboard."""
        if not self._pyperclip_available:
            logger.warning("Cannot write clipboard - pyperclip not available")
            return False
        
        try:
            self._pyperclip.copy(text)
            return True
        except Exception as e:
            logger.error(f"Failed to write clipboard: {e}")
            return False