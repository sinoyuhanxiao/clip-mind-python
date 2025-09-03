"""Settings window UI for ClipMind."""

import logging
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional

from ..config import APP_NAME

logger = logging.getLogger(__name__)


class SettingsWindow:
    """Settings window for configuring ClipMind."""
    
    def __init__(self, parent: tk.Tk) -> None:
        """Initialize settings window."""
        self.parent = parent
        self.window: Optional[tk.Toplevel] = None
        
        # Provider form variables
        self.provider_name_var = tk.StringVar()
        self.provider_type_var = tk.StringVar()
        self.endpoint_var = tk.StringVar()
        self.api_key_var = tk.StringVar()
        self.model_var = tk.StringVar()
        self.is_active_var = tk.BooleanVar()
        
        # Settings variables
        self.auto_start_var = tk.BooleanVar()
        
        # UI elements
        self.providers_tree: Optional[ttk.Treeview] = None
        
        # Callbacks
        self.get_providers_callback: Optional[Callable[[], List[dict]]] = None
        self.save_provider_callback: Optional[Callable[[Dict], None]] = None
        self.get_setting_callback: Optional[Callable[[str, str], str]] = None
        self.set_setting_callback: Optional[Callable[[str, str], None]] = None
        self.set_auto_start_callback: Optional[Callable[[bool], None]] = None
    
    def show(self) -> None:
        """Show the settings window."""
        if self.window and tk.Toplevel.winfo_exists(self.window):
            self.window.lift()
            return
        
        self._create_window()
        self._load_settings()
        self._refresh_providers()
    
    def _create_window(self) -> None:
        """Create the settings window."""
        self.window = tk.Toplevel(self.parent)
        self.window.title("ClipMind Settings")
        self.window.geometry("800x600")
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # Create notebook for tabs
        notebook = ttk.Notebook(self.window)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)
        
        # LLM Providers tab
        providers_frame = ttk.Frame(notebook)
        notebook.add(providers_frame, text="LLM Providers")
        self._create_providers_tab(providers_frame)
        
        # General Settings tab
        general_frame = ttk.Frame(notebook)
        notebook.add(general_frame, text="General")
        self._create_general_tab(general_frame)
        
        # Close button
        close_frame = ttk.Frame(self.window)
        close_frame.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(close_frame, text="Close", command=self._on_close).pack(side="right")
    
    def _create_providers_tab(self, parent: ttk.Frame) -> None:
        """Create LLM providers configuration tab."""
        # Providers list
        list_frame = ttk.LabelFrame(parent, text="Configured Providers", padding=10)
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        self.providers_tree = ttk.Treeview(
            list_frame, columns=("type", "endpoint", "model", "active"), show="headings"
        )
        self.providers_tree.heading("#0", text="Name")
        self.providers_tree.heading("type", text="Type")
        self.providers_tree.heading("endpoint", text="Endpoint")
        self.providers_tree.heading("model", text="Model")
        self.providers_tree.heading("active", text="Active")
        
        self.providers_tree.column("type", width=100)
        self.providers_tree.column("endpoint", width=200)
        self.providers_tree.column("model", width=150)
        self.providers_tree.column("active", width=80)
        
        self.providers_tree.pack(fill="both", expand=True)
        self.providers_tree.bind("<<TreeviewSelect>>", self._on_provider_select)
        
        # Provider form
        form_frame = ttk.LabelFrame(parent, text="Provider Configuration", padding=10)
        form_frame.pack(fill="x", padx=10, pady=(0, 10))
        
        # Form fields
        ttk.Label(form_frame, text="Name:").grid(row=0, column=0, sticky="w", padx=(0, 5))
        ttk.Entry(form_frame, textvariable=self.provider_name_var, width=30).grid(
            row=0, column=1, sticky="ew", padx=(0, 10)
        )
        
        ttk.Label(form_frame, text="Type:").grid(row=0, column=2, sticky="w", padx=(0, 5))
        type_combo = ttk.Combobox(
            form_frame, textvariable=self.provider_type_var, 
            values=["openai", "anthropic", "ollama"], state="readonly", width=15
        )
        type_combo.grid(row=0, column=3, sticky="ew")
        
        ttk.Label(form_frame, text="Endpoint:").grid(row=1, column=0, sticky="w", padx=(0, 5), pady=(5, 0))
        ttk.Entry(form_frame, textvariable=self.endpoint_var, width=50).grid(
            row=1, column=1, columnspan=3, sticky="ew", pady=(5, 0)
        )
        
        ttk.Label(form_frame, text="API Key:").grid(row=2, column=0, sticky="w", padx=(0, 5), pady=(5, 0))
        ttk.Entry(form_frame, textvariable=self.api_key_var, show="*", width=50).grid(
            row=2, column=1, columnspan=3, sticky="ew", pady=(5, 0)
        )
        
        ttk.Label(form_frame, text="Model:").grid(row=3, column=0, sticky="w", padx=(0, 5), pady=(5, 0))
        ttk.Entry(form_frame, textvariable=self.model_var, width=30).grid(
            row=3, column=1, sticky="ew", padx=(0, 10), pady=(5, 0)
        )
        
        ttk.Checkbutton(
            form_frame, text="Active", variable=self.is_active_var
        ).grid(row=3, column=2, columnspan=2, sticky="w", pady=(5, 0))
        
        # Configure grid weights
        form_frame.columnconfigure(1, weight=1)
        form_frame.columnconfigure(3, weight=1)
        
        # Buttons
        btn_frame = ttk.Frame(form_frame)
        btn_frame.grid(row=4, column=0, columnspan=4, pady=(10, 0))
        
        ttk.Button(btn_frame, text="Save Provider", command=self._on_save_provider).pack(side="left")
        ttk.Button(btn_frame, text="Clear Form", command=self._clear_provider_form).pack(
            side="left", padx=(10, 0)
        )
    
    def _create_general_tab(self, parent: ttk.Frame) -> None:
        """Create general settings tab."""
        settings_frame = ttk.LabelFrame(parent, text="Application Settings", padding=10)
        settings_frame.pack(fill="x", padx=10, pady=10)
        
        ttk.Checkbutton(
            settings_frame, text="Start with Windows", variable=self.auto_start_var,
            command=self._on_auto_start_changed
        ).pack(anchor="w")
        
        # Info section
        info_frame = ttk.LabelFrame(parent, text="Information", padding=10)
        info_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        info_text = tk.Text(info_frame, height=15, wrap=tk.WORD, state="disabled")
        info_text.pack(fill="both", expand=True)
        
        # Add helpful information
        info_content = """ClipMind Configuration Help:

                        LLM Providers:
                        • OpenAI: Requires API key from OpenAI platform
                        • Anthropic: Requires API key from Anthropic Console  
                        • Ollama: Local installation, default endpoint: http://localhost:11434

                        Hotkey Issues:
                        • Run as Administrator for hotkeys in elevated apps
                        • Ctrl+Win+C conflicts with Windows Color Filters
                        • Disable Color Filters shortcut in Windows Settings

                        Data Storage:
                        • Database: %APPDATA%\\ClipMind\\clipmind.db
                        • All captures and settings stored locally

                        Global Hotkeys:
                        • Ctrl+Alt+A: Start/stop capture session
                        • Ctrl+Win+C: Capture current clipboard (during session)
                        """
        
        info_text.config(state="normal")
        info_text.insert(1.0, info_content)
        info_text.config(state="disabled")
    
    def _load_settings(self) -> None:
        """Load current settings."""
        if self.get_setting_callback:
            auto_start = self.get_setting_callback("auto_start", "false")
            self.auto_start_var.set(auto_start.lower() == "true")
    
    def _refresh_providers(self) -> None:
        """Refresh providers tree."""
        if not self.providers_tree or not self.get_providers_callback:
            return
        
        # Clear existing items
        for item in self.providers_tree.get_children():
            self.providers_tree.delete(item)
        
        # Add providers
        providers = self.get_providers_callback()
        for provider in providers:
            self.providers_tree.insert("", "end", text=provider["name"], values=(
                provider["type"],
                provider["endpoint"] or "(default)",
                provider["model"],
                "Yes" if provider["is_active"] else "No"
            ))
    
    def _on_provider_select(self, event: tk.Event) -> None:
        """Handle provider selection."""
        if not self.providers_tree:
            return
        
        selection = self.providers_tree.selection()
        if not selection:
            return
        
        item = self.providers_tree.item(selection[0])
        provider_name = item["text"]
        
        # Find provider data
        if self.get_providers_callback:
            providers = self.get_providers_callback()
            for provider in providers:
                if provider["name"] == provider_name:
                    self._load_provider_form(provider)
                    break
    
    def _load_provider_form(self, provider: dict) -> None:
        """Load provider data into form."""
        self.provider_name_var.set(provider["name"])
        self.provider_type_var.set(provider["type"])
        self.endpoint_var.set(provider["endpoint"] or "")
        self.api_key_var.set(provider["api_key"] or "")
        self.model_var.set(provider["model"] or "")
        self.is_active_var.set(bool(provider["is_active"]))
    
    def _clear_provider_form(self) -> None:
        """Clear provider form."""
        self.provider_name_var.set("")
        self.provider_type_var.set("")
        self.endpoint_var.set("")
        self.api_key_var.set("")
        self.model_var.set("")
        self.is_active_var.set(False)
    
    def _on_save_provider(self) -> None:
        """Handle save provider button."""
        if not self.save_provider_callback:
            return
        
        # Validate required fields
        if not self.provider_name_var.get() or not self.provider_type_var.get():
            messagebox.showerror("Validation Error", "Name and Type are required")
            return
        
        provider_data = {
            "name": self.provider_name_var.get(),
            "type": self.provider_type_var.get(),
            "endpoint": self.endpoint_var.get(),
            "api_key": self.api_key_var.get(),
            "model": self.model_var.get(),
            "is_active": self.is_active_var.get()
        }
        
        try:
            self.save_provider_callback(provider_data)
            self._refresh_providers()
            messagebox.showinfo("Success", "Provider saved successfully")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save provider: {e}")
    
    def _on_auto_start_changed(self) -> None:
        """Handle auto-start checkbox change."""
        if self.set_setting_callback and self.set_auto_start_callback:
            enabled = self.auto_start_var.get()
            self.set_setting_callback("auto_start", str(enabled).lower())
            self.set_auto_start_callback(enabled)
    
    def _on_close(self) -> None:
        """Handle window close."""
        if self.window:
            self.window.destroy()
            self.window = None
    
    def set_callbacks(self, get_providers: Callable[[], List[dict]],
                     save_provider: Callable[[Dict], None],
                     get_setting: Callable[[str, str], str],
                     set_setting: Callable[[str, str], None],
                     set_auto_start: Callable[[bool], None]) -> None:
        """Set callback functions."""
        self.get_providers_callback = get_providers
        self.save_provider_callback = save_provider
        self.get_setting_callback = get_setting
        self.set_setting_callback = set_setting
        self.set_auto_start_callback = set_auto_start