"""Main application module for ClipMind."""

import json
import logging
import queue
import threading
import tkinter as tk
from typing import Dict, List, Optional

from .config import (
    APP_NAME, 
    STATE_CAPTURING, 
    STATE_IDLE, 
    STATE_REVIEWING,
    get_db_path
)
from .db import Database
from .services.clipboard import ClipboardService
from .services.hotkeys import HotkeyService
from .services.llm import LLMService
from .services.tray import TrayService
from .ui.dock import DockWindow
from .ui.review import ReviewWindow
from .ui.settings import SettingsWindow
from .ui.templates import TemplatesWindow
from .utils import ensure_startup, get_foreground_app, is_admin

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ClipMindApp:
    """Main ClipMind application."""
    
    def __init__(self) -> None:
        """Initialize the application."""
        # Core components
        self.root = tk.Tk()
        self.db = Database(get_db_path())
        
        # Services
        self.clipboard_service = ClipboardService()
        self.hotkey_service = HotkeyService()
        self.tray_service = TrayService()
        self.llm_service = LLMService(self.db)
        
        # UI components
        self.dock_window = DockWindow(self.root)
        self.review_window = ReviewWindow(self.root)
        self.settings_window = SettingsWindow(self.root)
        self.templates_window = TemplatesWindow(self.root)
        
        # Application state
        self.state = STATE_IDLE
        self.current_session_id: Optional[int] = None
        self.recent_items: List[str] = []
        self.items_lock = threading.Lock()
        
        # UI update queue for thread safety
        self.ui_queue: queue.Queue = queue.Queue()
        
        # Setup
        self._setup_callbacks()
        self._setup_services()
        self._setup_ui_updates()
        
        # Show admin warning if needed
        if not is_admin():
            self._show_admin_warning()
        
        logger.info("ClipMind application initialized")
    
    def _setup_callbacks(self) -> None:
        """Setup callbacks between UI components and services."""
        # Dock window callbacks
        self.dock_window.set_callbacks(
            toggle=self.toggle_capture,
            review=self.open_review,
            capture=self.manual_capture,
            templates=self.open_templates,
            settings=self.open_settings,
            clear=self.clear_current_session,
            delete_item=self.delete_item,
            update_item=self.update_item,
            add_item=self.add_item
        )
        
        # Review window callbacks
        self.review_window.set_callbacks(
            export_callback=self.export_session,
            run_template_callback=self.run_template,
            get_items_callback=self.get_current_session_items,
            get_templates_callback=self.get_templates_list,
            get_providers_callback=self.get_providers_list,
            update_item_callback=self.update_item,
            delete_item_callback=self.delete_item,
            clear_items_callback=self.clear_current_session,
            add_item_callback=self.add_item
        )
        
        # Settings window callbacks
        self.settings_window.set_callbacks(
            get_providers=self.get_providers_list,
            save_provider=self.save_provider,
            get_setting=self.get_setting,
            set_setting=self.set_setting,
            set_auto_start=self.set_auto_start
        )
        
        # Templates window callbacks
        self.templates_window.set_callbacks(
            get_templates=self.get_templates_list,
            save_template=self.save_template
        )
        
        # Root window close handler
        self.root.protocol("WM_DELETE_WINDOW", self.on_close_request)
    
    def _setup_services(self) -> None:
        """Setup and start services."""
        # Register hotkeys
        registered_hotkeys = self.hotkey_service.register_hotkeys(
            toggle_callback=self._safe_ui_call(self.toggle_capture),
            capture_callback=self._safe_ui_call(self.auto_capture)
        )
        self.dock_window.update_hotkey_status(registered_hotkeys)
        
        # Start system tray
        self.tray_service.start(
            show_callback=self._safe_ui_call(self.toggle_dock_visibility),
            review_callback=self._safe_ui_call(self.open_review),
            toggle_callback=self._safe_ui_call(self.toggle_capture),
            settings_callback=self._safe_ui_call(self.open_settings),
            exit_callback=self._safe_ui_call(self.quit_application)
        )
    
    def _setup_ui_updates(self) -> None:
        """Setup periodic UI updates."""
        self._process_ui_queue()
        self.root.after(100, self._setup_ui_updates)  # Check every 100ms
    
    def _process_ui_queue(self) -> None:
        """Process queued UI updates."""
        try:
            while True:
                callback = self.ui_queue.get_nowait()
                callback()
        except queue.Empty:
            pass
    
    def _safe_ui_call(self, callback):
        """Wrap callback for safe cross-thread UI calls."""
        def wrapper(*args, **kwargs):
            self.ui_queue.put(lambda: callback(*args, **kwargs))
        return wrapper
    
    def _show_admin_warning(self) -> None:
        """Show admin warning for hotkey functionality."""
        self.dock_window.show_toast(
            "Tip: Run as Administrator for hotkeys to work in elevated apps."
        )
    
    # Application state management
    def toggle_capture(self) -> None:
        """Toggle capture session on/off."""
        if self.state != STATE_CAPTURING:
            self._start_capture()
        else:
            self._stop_capture()
    
    def _start_capture(self) -> None:
        """Start a new capture session."""
        self.current_session_id = self.db.create_session()
        self.state = STATE_CAPTURING
        self.recent_items.clear()
        
        self.dock_window.update_state(self.state, self.current_session_id, 0)
        self.dock_window.show_toast("Capture started.")
        
        logger.info(f"Started capture session {self.current_session_id}")
    
    def _stop_capture(self) -> None:
        """Stop current capture session."""
        if self.current_session_id:
            self.db.close_session(self.current_session_id, STATE_REVIEWING)
        
        self.state = STATE_REVIEWING
        self.dock_window.update_state(self.state, self.current_session_id, len(self.recent_items))
        self.dock_window.show_toast("Capture stopped. Ready to review.")
        
        logger.info(f"Stopped capture session {self.current_session_id}")
        
        # Auto-open review window
        self.open_review()
    
    def manual_capture(self) -> None:
        """Manually capture current clipboard content."""
        if not self._ensure_active_session():
            return
        
        text = self.clipboard_service.read_text()
        if not text or not text.strip():
            self.dock_window.show_toast("Clipboard empty (text).")
            return
        
        source_app = get_foreground_app()
        self.db.add_item(self.current_session_id, text, source_app)
        
        with self.items_lock:
            self.recent_items.append(text)
            if len(self.recent_items) > 20:  # Keep last 20 items
                self.recent_items.pop(0)
        
        self._update_dock_recent_items()
        self.dock_window.update_state(self.state, self.current_session_id, len(self.recent_items))
        self.dock_window.show_toast("Captured from clipboard.")
        
        logger.info("Manual capture completed")
    
    def auto_capture(self) -> None:
        """Auto-capture triggered by hotkey - copies selected text and captures it."""
        # If not currently capturing, start a new session
        if self.state != STATE_CAPTURING:
            self._start_capture()
        
        # First, copy the selected text to clipboard
        try:
            import keyboard
            keyboard.send('ctrl+c')
            # Small delay to ensure clipboard is updated
            import time
            time.sleep(1)
        except ImportError:
            logger.warning("keyboard library not available - cannot auto-copy selected text")
            # Fall back to reading existing clipboard content
        except Exception as e:
            logger.error(f"Failed to copy selected text: {e}")
            # Fall back to reading existing clipboard content
        
        text = self.clipboard_service.read_text()
        if not text or not text.strip():
            logger.warning("No text found in clipboard after auto-copy attempt")
            return
        
        source_app = get_foreground_app()
        self.db.add_item(self.current_session_id, text, source_app)
        
        with self.items_lock:
            self.recent_items.append(text)
            if len(self.recent_items) > 20:
                self.recent_items.pop(0)
        
        self._update_dock_recent_items()
        self.dock_window.update_state(self.state, self.current_session_id, len(self.recent_items))
        
        logger.info("Auto capture completed")
    
    def _ensure_active_session(self) -> bool:
        """Ensure there's an active capture session."""
        if self.state != STATE_CAPTURING:
            if self.state == STATE_IDLE:
                if self.dock_window.ask_yes_no("No active session. Start capturing now?"):
                    self.toggle_capture()
                    return True
                else:
                    return False
            else:
                self.dock_window.show_error("Session is not in CAPTURING state.")
                return False
        
        if not self.current_session_id:
            self.current_session_id = self.db.create_session()
        
        return True
    
    # UI window management
    def open_review(self) -> None:
        """Open review window."""
        self.review_window.show()
    
    def open_settings(self) -> None:
        """Open settings window."""
        self.settings_window.show()
    
    def open_templates(self) -> None:
        """Open templates window."""
        self.templates_window.show()
    
    def toggle_dock_visibility(self) -> None:
        """Toggle dock window visibility."""
        if self.root.winfo_viewable():
            self.root.withdraw()
        else:
            self.root.deiconify()
            self.root.lift()
    
    # Data access methods for UI callbacks
    def get_current_session_items(self) -> List[dict]:
        """Get items from current session."""
        if not self.current_session_id:
            return []
        
        items = self.db.get_session_items(self.current_session_id)
        return [dict(item) for item in items]
    
    def get_templates_list(self) -> List[dict]:
        """Get list of all templates."""
        templates = self.db.list_templates()
        return [dict(template) for template in templates]
    
    def get_providers_list(self) -> List[dict]:
        """Get list of all LLM providers."""
        providers = self.db.list_providers()
        return [dict(provider) for provider in providers]
    
    def save_template(self, template_data: Dict) -> None:
        """Save a template."""
        self.db.create_template(
            name=template_data["name"],
            description=template_data["description"],
            content=template_data["content"],
            variables=template_data["variables"],
            category=template_data["category"],
            is_favorite=1 if template_data["is_favorite"] else 0
        )
        logger.info(f"Saved template: {template_data['name']}")
    
    def save_provider(self, provider_data: Dict) -> None:
        """Save an LLM provider."""
        self.db.upsert_provider(
            name=provider_data["name"],
            provider_type=provider_data["type"],
            endpoint=provider_data["endpoint"],
            api_key=provider_data["api_key"],
            model=provider_data["model"],
            is_active=1 if provider_data["is_active"] else 0
        )
        logger.info(f"Saved provider: {provider_data['name']}")
    
    def get_setting(self, key: str, default: str = "") -> str:
        """Get application setting."""
        return self.db.get_setting(key, default) or default
    
    def set_setting(self, key: str, value: str) -> None:
        """Set application setting."""
        self.db.set_setting(key, value)
    
    def set_auto_start(self, enabled: bool) -> None:
        """Set auto-start with Windows."""
        ensure_startup(enabled)
        logger.info(f"Auto-start {'enabled' if enabled else 'disabled'}")
    
    def export_session(self, filename: str, format_type: str) -> None:
        """Export current session data."""
        if not self.current_session_id:
            raise ValueError("No active session to export")
        
        items = self.get_current_session_items()
        
        if format_type == "json":
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(items, f, indent=2, ensure_ascii=False)
        else:  # txt format
            with open(filename, 'w', encoding='utf-8') as f:
                for i, item in enumerate(items, 1):
                    f.write(f"=== Item {i} ===\\n")
                    f.write(f"Timestamp: {item.get('timestamp', '')}\\n")
                    f.write(f"Source: {item.get('source_app', '')}\\n")
                    f.write(f"Content:\\n{item.get('content', '')}\\n\\n")
        
        logger.info(f"Exported session to {filename} ({format_type})")
    
    def run_template(self, template_name: str, provider_name: str) -> str:
        """Run a template with LLM provider."""
        # Get template
        templates = self.get_templates_list()
        template = None
        for t in templates:
            if t["name"] == template_name:
                template = t
                break
        
        if not template:
            return f"Template '{template_name}' not found"
        
        # Get session items for template variables
        items = self.get_current_session_items()
        captured_text = "\\n\\n".join([item.get("content", "") for item in items])
        
        # Simple variable substitution
        prompt = template["content"]
        if "{captured_text}" in prompt:
            prompt = prompt.replace("{captured_text}", captured_text)
        
        # Process with LLM
        provider_model, response = self.llm_service.process_text(provider_name, prompt)
        
        # Save response
        if self.current_session_id:
            self.db.save_llm_response(
                template_id=template["id"],
                session_id=self.current_session_id,
                prompt=prompt,
                response=response,
                provider=provider_name,
                model=provider_model
            )
        
        # Update template usage
        self.db.increment_template_usage(template["id"])
        
        logger.info(f"Ran template '{template_name}' with provider '{provider_name}'")
        return response
    
    def update_item(self, item_id: int, content: str, source_app: str) -> None:
        """Update an existing captured item."""
        self.db.update_item(item_id, content, source_app)
        
        # Update recent items list if this item is in it
        with self.items_lock:
            # Refresh recent items from database
            if self.current_session_id:
                items = self.get_current_session_items()
                self.recent_items = [item.get("content", "") for item in items[-20:]]
                self._update_dock_recent_items()
        
        logger.info(f"Updated item {item_id}")
    
    def delete_item(self, item_id: int) -> None:
        """Delete a captured item."""
        self.db.delete_item(item_id)
        
        # Update recent items list
        with self.items_lock:
            if self.current_session_id:
                items = self.get_current_session_items()
                self.recent_items = [item.get("content", "") for item in items[-20:]]
                self._update_dock_recent_items()
                self.dock_window.update_state(self.state, self.current_session_id, len(items))
        
        logger.info(f"Deleted item {item_id}")
    
    def clear_current_session(self) -> None:
        """Clear all items from the current session."""
        if not self.current_session_id:
            return
        
        self.db.clear_session_items(self.current_session_id)
        
        # Update UI
        with self.items_lock:
            self.recent_items.clear()
            self._update_dock_recent_items()
            self.dock_window.update_state(self.state, self.current_session_id, 0)
        
        logger.info(f"Cleared all items from session {self.current_session_id}")
    
    def _update_dock_recent_items(self) -> None:
        """Update dock recent items with current session items."""
        if not self.current_session_id:
            self.dock_window.update_recent_items([])
            return
        
        items = self.get_current_session_items()
        # Use the new method that includes IDs for deletion
        self.dock_window.update_recent_items_with_ids(items[-20:])  # Show last 20 items
    
    def add_item(self, content: str, source_app: str) -> None:
        """Add a new item to the current session."""
        if not self.current_session_id:
            # Create a new session if none exists
            self.current_session_id = self.db.create_session()
            self.state = STATE_CAPTURING
        
        item_id = self.db.add_item(self.current_session_id, content, source_app)
        
        # Update recent items list
        with self.items_lock:
            self.recent_items.append(content)
            if len(self.recent_items) > 20:
                self.recent_items.pop(0)
            
            items = self.get_current_session_items()
            self._update_dock_recent_items()
            self.dock_window.update_state(self.state, self.current_session_id, len(items))
        
        logger.info(f"Added new item {item_id} to session {self.current_session_id}")
    
    # Application lifecycle
    def on_close_request(self) -> None:
        """Handle main window close request."""
        # Hide to tray instead of closing
        self.root.withdraw()
    
    def quit_application(self) -> None:
        """Quit the application completely."""
        logger.info("Shutting down ClipMind")
        
        # Cleanup services
        self.hotkey_service.cleanup()
        self.tray_service.stop()
        
        # Close database
        self.db.close()
        
        # Quit
        self.root.quit()
    
    def run(self) -> None:
        """Run the application main loop."""
        logger.info("Starting ClipMind main loop")
        self.root.mainloop()


def main() -> None:
    """Main entry point."""
    try:
        app = ClipMindApp()
        app.run()
    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
    except Exception as e:
        logger.error(f"Application error: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()