"""Text preview window UI for ClipMind."""

import logging
import tkinter as tk
from tkinter import messagebox, ttk
from typing import List, Optional

logger = logging.getLogger(__name__)


class TextPreviewWindow:
    """Text preview window for viewing all captured items in one text area."""
    
    def __init__(self, parent: tk.Tk) -> None:
        """Initialize text preview window."""
        self.parent = parent
        self.window: Optional[tk.Toplevel] = None
        self.text_area: Optional[tk.Text] = None
        self.items: List[dict] = []
    
    def show(self, items: List[dict]) -> None:
        """Show the text preview window with items."""
        self.items = items
        
        if self.window and tk.Toplevel.winfo_exists(self.window):
            self._refresh_content()
            self.window.lift()
            return
        
        self._create_window()
        self._refresh_content()
    
    def _create_window(self) -> None:
        """Create the text preview window."""
        self.window = tk.Toplevel(self.parent)
        self.window.title("ClipMind - Text Preview")
        self.window.geometry("800x600")
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # Main container
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Header
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill="x", pady=(0, 10))
        
        ttk.Label(
            header_frame, text="Text Preview - All Captured Items", 
            font=("Segoe UI", 14, "bold")
        ).pack(side="left")
        
        # Buttons
        button_frame = ttk.Frame(header_frame)
        button_frame.pack(side="right")
        
        ttk.Button(button_frame, text="Copy All", command=self._copy_all).pack(side="left", padx=(0, 6))
        ttk.Button(button_frame, text="Close", command=self._on_close).pack(side="left")
        
        # Text area with scrollbar
        text_frame = ttk.Frame(main_frame)
        text_frame.pack(fill="both", expand=True)
        
        self.text_area = tk.Text(text_frame, wrap=tk.WORD, font=("Consolas", 10))
        scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=self.text_area.yview)
        self.text_area.configure(yscrollcommand=scrollbar.set)
        
        self.text_area.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Status bar
        self.status_var = tk.StringVar()
        status_bar = ttk.Label(main_frame, textvariable=self.status_var, relief="sunken")
        status_bar.pack(fill="x", pady=(10, 0))
    
    def _refresh_content(self) -> None:
        """Refresh the text content."""
        if not self.text_area:
            return
        
        self.text_area.delete(1.0, tk.END)
        
        if not self.items:
            self.text_area.insert(1.0, "No items to preview.")
            self.status_var.set("No items")
            return
        
        content_parts = []
        for item in self.items:
            content = item.get("content", "")
            content_parts.append(content)
        
        full_text = "\n".join(content_parts)
        self.text_area.insert(1.0, full_text)
        
        # Update status
        total_chars = len(full_text)
        self.status_var.set(f"{len(self.items)} items, {total_chars:,} characters")
    
    def _copy_all(self) -> None:
        """Copy all text to clipboard."""
        if not self.text_area:
            return
        
        try:
            import pyperclip
            content = self.text_area.get(1.0, tk.END)
            pyperclip.copy(content)
            messagebox.showinfo("Copied", "All text copied to clipboard!")
        except ImportError:
            # Fallback to tkinter clipboard
            content = self.text_area.get(1.0, tk.END)
            self.window.clipboard_clear()
            self.window.clipboard_append(content)
            messagebox.showinfo("Copied", "All text copied to clipboard!")
        except Exception as e:
            messagebox.showerror("Copy Error", f"Failed to copy text: {e}")
    
    def _on_close(self) -> None:
        """Handle window close."""
        if self.window:
            self.window.destroy()
            self.window = None