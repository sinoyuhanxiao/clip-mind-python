"""Review window UI for ClipMind."""

import json
import logging
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, List, Optional

from ..config import APP_NAME
from ..utils import human_timestamp
from .preview import TextPreviewWindow

logger = logging.getLogger(__name__)


class ReviewWindow:
    """Review window for viewing and exporting captured items."""
    
    def __init__(self, parent: tk.Tk) -> None:
        """Initialize review window."""
        self.parent = parent
        self.window: Optional[tk.Toplevel] = None
        self.items_tree: Optional[ttk.Treeview] = None
        self.template_combo: Optional[ttk.Combobox] = None
        self.provider_combo: Optional[ttk.Combobox] = None
        self.response_text: Optional[tk.Text] = None
        self.preview_window: Optional[TextPreviewWindow] = None
        
        # Callbacks
        self.export_callback: Optional[Callable[[str, str], None]] = None
        self.run_template_callback: Optional[Callable[[str, str], str]] = None
        self.get_items_callback: Optional[Callable[[], List[dict]]] = None
        self.get_templates_callback: Optional[Callable[[], List[dict]]] = None
        self.get_providers_callback: Optional[Callable[[], List[dict]]] = None
        self.update_item_callback: Optional[Callable[[int, str, str], None]] = None
        self.delete_item_callback: Optional[Callable[[int], None]] = None
        self.clear_items_callback: Optional[Callable[[], None]] = None
        self.add_item_callback: Optional[Callable[[str, str], None]] = None
    
    def show(self) -> None:
        """Show the review window."""
        if self.window and tk.Toplevel.winfo_exists(self.window):
            self.window.lift()
            return
        
        self._create_window()
        self._refresh_data()
    
    def _create_window(self) -> None:
        """Create the review window."""
        self.window = tk.Toplevel(self.parent)
        self.window.title("ClipMind Review")
        
        # Maximize window
        try:
            self.window.state("zoomed")
        except Exception:
            # Fallback to full screen geometry
            screen_width = self.window.winfo_screenwidth()
            screen_height = self.window.winfo_screenheight()
            self.window.geometry(f"{screen_width}x{screen_height}+0+0")
        
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # Main container
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Header
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill="x", pady=(0, 10))
        
        ttk.Label(
            header_frame, text="Review Captured Items", font=("Segoe UI", 14, "bold")
        ).pack(side="left")
        
        # Button frame for header buttons
        button_frame = ttk.Frame(header_frame)
        button_frame.pack(side="right")
        
        ttk.Button(button_frame, text="Export", command=self._on_export).pack(side="left", padx=(0, 6))
        ttk.Button(button_frame, text="Text Preview", command=self._on_text_preview).pack(side="left", padx=(0, 6))
        ttk.Button(button_frame, text="Close", command=self._on_close).pack(side="left")
        
        # Items frame with tree and buttons
        items_frame = ttk.Frame(main_frame)
        items_frame.pack(fill="both", expand=True, pady=(0, 10))
        
        # Items tree
        tree_frame = ttk.Frame(items_frame)
        tree_frame.pack(fill="both", expand=True, side="left")
        
        self.items_tree = ttk.Treeview(
            tree_frame, columns=("id", "timestamp", "source", "content"), show="headings"
        )
        self.items_tree.heading("id", text="ID")
        self.items_tree.heading("timestamp", text="Timestamp")
        self.items_tree.heading("source", text="Source App")
        self.items_tree.heading("content", text="Content")
        
        self.items_tree.column("id", width=50, anchor="w")
        self.items_tree.column("timestamp", width=160, anchor="w")
        self.items_tree.column("source", width=160, anchor="w")
        self.items_tree.column("content", width=600, anchor="w")
        
        # Tree scrollbar
        tree_scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.items_tree.yview)
        self.items_tree.configure(yscrollcommand=tree_scrollbar.set)
        
        self.items_tree.pack(side="left", fill="both", expand=True)
        tree_scrollbar.pack(side="right", fill="y")
        
        # Item action buttons
        item_buttons_frame = ttk.Frame(items_frame)
        item_buttons_frame.pack(side="right", fill="y", padx=(10, 0))
        
        ttk.Button(item_buttons_frame, text="Add", command=self._on_add_item).pack(fill="x", pady=(0, 6))
        ttk.Button(item_buttons_frame, text="Edit", command=self._on_edit_item).pack(fill="x", pady=(0, 6))
        ttk.Button(item_buttons_frame, text="Delete", command=self._on_delete_item).pack(fill="x", pady=(0, 6))
        ttk.Button(item_buttons_frame, text="Clear All", command=self._on_clear_all).pack(fill="x", pady=(0, 6))
        
        # Double-click to edit
        self.items_tree.bind("<Double-1>", lambda e: self._on_edit_item())
        
        # Template/LLM controls
        template_frame = ttk.Frame(main_frame)
        template_frame.pack(fill="x", pady=(0, 10))
        
        ttk.Label(template_frame, text="Template:").pack(side="left")
        
        self.template_combo = ttk.Combobox(
            template_frame, state="readonly", width=40
        )
        self.template_combo.pack(side="left", padx=(6, 6))
        
        ttk.Button(template_frame, text="Run", command=self._on_run_template).pack(side="left")
        
        ttk.Label(template_frame, text="Provider:").pack(side="left", padx=(12, 0))
        
        self.provider_combo = ttk.Combobox(
            template_frame, state="readonly", width=24
        )
        self.provider_combo.pack(side="left", padx=(6, 6))
        
        # Response area
        response_frame = ttk.LabelFrame(main_frame, text="LLM Response", padding=5)
        response_frame.pack(fill="both", expand=True)
        
        self.response_text = tk.Text(response_frame, height=8, wrap=tk.WORD)
        response_scrollbar = ttk.Scrollbar(response_frame, orient="vertical", command=self.response_text.yview)
        self.response_text.configure(yscrollcommand=response_scrollbar.set)
        
        self.response_text.pack(side="left", fill="both", expand=True)
        response_scrollbar.pack(side="right", fill="y")
    
    def _refresh_data(self) -> None:
        """Refresh all data in the window."""
        self._refresh_items()
        self._refresh_templates()
        self._refresh_providers()
    
    def _refresh_items(self) -> None:
        """Refresh items tree."""
        if not self.items_tree or not self.get_items_callback:
            return
        
        # Clear existing items
        for item in self.items_tree.get_children():
            self.items_tree.delete(item)
        
        # Add current items
        items = self.get_items_callback()
        for item in items:
            item_id = item.get("id", "")
            timestamp = human_timestamp(item.get("timestamp", ""))
            source = item.get("source_app", "")
            content = item.get("content", "")
            
            # Truncate content for display
            display_content = content[:100] + "..." if len(content) > 100 else content
            display_content = display_content.replace("\n", " ").replace("\r", " ")
            
            self.items_tree.insert("", "end", values=(item_id, timestamp, source, display_content))
    
    def _refresh_templates(self) -> None:
        """Refresh template combo box."""
        if not self.template_combo or not self.get_templates_callback:
            return
        
        templates = self.get_templates_callback()
        template_names = [f"{t['name']} - {t['description']}" for t in templates]
        
        self.template_combo.configure(values=template_names)
        if template_names:
            self.template_combo.current(0)
    
    def _refresh_providers(self) -> None:
        """Refresh provider combo box."""
        if not self.provider_combo or not self.get_providers_callback:
            return
        
        providers = self.get_providers_callback()
        provider_names = [p["name"] for p in providers if p.get("is_active")]
        
        self.provider_combo.configure(values=provider_names)
        if provider_names:
            self.provider_combo.current(0)
    
    def _on_export(self) -> None:
        """Handle export button click."""
        if not self.export_callback:
            return
        
        # Ask for export format
        format_choice = messagebox.askyesno(
            "Export Format", 
            "Choose export format:\\nYes = JSON\\nNo = Text"
        )
        export_format = "json" if format_choice else "txt"
        
        # Ask for file location
        if export_format == "json":
            filename = filedialog.asksaveasfilename(
                title="Export as JSON",
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
        else:
            filename = filedialog.asksaveasfilename(
                title="Export as Text",
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
        
        if filename:
            try:
                self.export_callback(filename, export_format)
                messagebox.showinfo("Export", f"Exported successfully to {filename}")
            except Exception as e:
                messagebox.showerror("Export Error", f"Failed to export: {e}")
    
    def _on_run_template(self) -> None:
        """Handle run template button click."""
        if not self.run_template_callback or not self.template_combo or not self.provider_combo:
            return
        
        template_selection = self.template_combo.get()
        provider_selection = self.provider_combo.get()
        
        if not template_selection or not provider_selection:
            messagebox.showwarning("Missing Selection", "Please select both template and provider")
            return
        
        # Extract template name (before " - ")
        template_name = template_selection.split(" - ")[0]
        
        try:
            # Show processing message
            if self.response_text:
                self.response_text.delete(1.0, tk.END)
                self.response_text.insert(1.0, "Processing...")
                self.response_text.update()
            
            # Run template
            response = self.run_template_callback(template_name, provider_selection)
            
            # Display response
            if self.response_text:
                self.response_text.delete(1.0, tk.END)
                self.response_text.insert(1.0, response)
        
        except Exception as e:
            logger.error(f"Template execution error: {e}")
            if self.response_text:
                self.response_text.delete(1.0, tk.END)
                self.response_text.insert(1.0, f"Error: {e}")
    
    def _on_text_preview(self) -> None:
        """Handle text preview button click."""
        if not self.get_items_callback:
            return
        
        items = self.get_items_callback()
        if not items:
            messagebox.showinfo("No Items", "No items to preview.")
            return
        
        if not self.preview_window:
            self.preview_window = TextPreviewWindow(self.parent)
        
        self.preview_window.show(items)
    
    def _on_edit_item(self) -> None:
        """Handle edit item button click."""
        selection = self.items_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select an item to edit.")
            return
        
        item_values = self.items_tree.item(selection[0])["values"]
        if not item_values:
            return
        
        item_id = item_values[0]
        current_source = item_values[2]
        
        # Get full content from database
        items = self.get_items_callback() if self.get_items_callback else []
        current_content = ""
        for item in items:
            if item.get("id") == item_id:
                current_content = item.get("content", "")
                break
        
        # Create edit dialog
        self._show_edit_dialog(item_id, current_content, current_source)
    
    def _on_add_item(self) -> None:
        """Handle add item button click."""
        self._show_add_dialog()
    
    def _on_delete_item(self) -> None:
        """Handle delete item button click."""
        selection = self.items_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select an item to delete.")
            return
        
        item_values = self.items_tree.item(selection[0])["values"]
        if not item_values:
            return
        
        item_id = item_values[0]
        
        # Direct delete without confirmation
        if self.delete_item_callback:
            try:
                self.delete_item_callback(item_id)
                self._refresh_items()
            except Exception as e:
                messagebox.showerror("Delete Error", f"Failed to delete item: {e}")
    
    def _on_clear_all(self) -> None:
        """Handle clear all button click."""
        if not self.get_items_callback:
            return
        
        items = self.get_items_callback()
        if not items:
            return
        
        if self.clear_items_callback:
            try:
                self.clear_items_callback()
                self._refresh_items()
            except Exception as e:
                messagebox.showerror("Clear Error", f"Failed to clear items: {e}")
    
    def _show_edit_dialog(self, item_id: int, current_content: str, current_source: str) -> None:
        """Show edit dialog for an item."""
        dialog = tk.Toplevel(self.window)
        dialog.title("Edit Item")
        dialog.geometry("600x450")
        dialog.transient(self.window)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (600 // 2)
        y = (dialog.winfo_screenheight() // 2) - (450 // 2)
        dialog.geometry(f"600x450+{x}+{y}")
        
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Source app field
        ttk.Label(main_frame, text="Source App:").pack(anchor="w")
        source_entry = ttk.Entry(main_frame, width=50)
        source_entry.pack(fill="x", pady=(0, 10))
        source_entry.insert(0, current_source)
        
        # Buttons - PACK FIRST to reserve space at bottom
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(side="bottom", fill="x", pady=(10, 0))
        
        def save_changes():
            new_content = content_text.get(1.0, tk.END).strip()
            new_source = source_entry.get().strip()
            
            if not new_content:
                messagebox.showwarning("Invalid Input", "Content cannot be empty.")
                return
            
            if self.update_item_callback:
                try:
                    self.update_item_callback(item_id, new_content, new_source)
                    self._refresh_items()
                    dialog.destroy()
                except Exception as e:
                    messagebox.showerror("Update Error", f"Failed to update item: {e}")
        
        ttk.Button(button_frame, text="Save", command=save_changes).pack(side="right", padx=(6, 0))
        ttk.Button(button_frame, text="Cancel", command=dialog.destroy).pack(side="right")
        
        # Content field - PACK AFTER buttons to fill remaining space
        ttk.Label(main_frame, text="Content:").pack(anchor="w")
        content_frame = ttk.Frame(main_frame)
        content_frame.pack(fill="both", expand=True, pady=(0, 10))
        
        content_text = tk.Text(content_frame, wrap=tk.WORD)
        content_scrollbar = ttk.Scrollbar(content_frame, orient="vertical", command=content_text.yview)
        content_text.configure(yscrollcommand=content_scrollbar.set)
        
        content_text.pack(side="left", fill="both", expand=True)
        content_scrollbar.pack(side="right", fill="y")
        content_text.insert(1.0, current_content)
    
    def _show_add_dialog(self) -> None:
        """Show add dialog for creating a new item."""
        dialog = tk.Toplevel(self.window)
        dialog.title("Add New Item")
        dialog.geometry("600x450")
        dialog.transient(self.window)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (600 // 2)
        y = (dialog.winfo_screenheight() // 2) - (450 // 2)
        dialog.geometry(f"600x450+{x}+{y}")
        
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Source app field
        ttk.Label(main_frame, text="Source App:").pack(anchor="w")
        source_entry = ttk.Entry(main_frame, width=50)
        source_entry.pack(fill="x", pady=(0, 10))
        source_entry.insert(0, "Manual Entry")  # Default value
        
        # Buttons - PACK FIRST to reserve space at bottom
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(side="bottom", fill="x", pady=(10, 0))
        
        def save_item():
            new_content = content_text.get(1.0, tk.END).strip()
            new_source = source_entry.get().strip()
            
            if not new_content:
                messagebox.showwarning("Invalid Input", "Content cannot be empty.")
                return
            
            if not new_source:
                new_source = "Manual Entry"
            
            if self.add_item_callback:
                try:
                    self.add_item_callback(new_content, new_source)
                    self._refresh_items()
                    dialog.destroy()
                except Exception as e:
                    messagebox.showerror("Add Error", f"Failed to add item: {e}")
        
        ttk.Button(button_frame, text="Save", command=save_item).pack(side="right", padx=(6, 0))
        ttk.Button(button_frame, text="Cancel", command=dialog.destroy).pack(side="right")
        
        # Content field - PACK AFTER buttons to fill remaining space
        ttk.Label(main_frame, text="Content:").pack(anchor="w")
        content_frame = ttk.Frame(main_frame)
        content_frame.pack(fill="both", expand=True, pady=(0, 10))
        
        content_text = tk.Text(content_frame, wrap=tk.WORD)
        content_scrollbar = ttk.Scrollbar(content_frame, orient="vertical", command=content_text.yview)
        content_text.configure(yscrollcommand=content_scrollbar.set)
        
        content_text.pack(side="left", fill="both", expand=True)
        content_scrollbar.pack(side="right", fill="y")
        content_text.focus_set()  # Focus on content field
    
    def _on_close(self) -> None:
        """Handle window close."""
        if self.window:
            self.window.destroy()
            self.window = None
    
    def set_callbacks(self, export_callback: Callable[[str, str], None],
                     run_template_callback: Callable[[str, str], str],
                     get_items_callback: Callable[[], List[dict]],
                     get_templates_callback: Callable[[], List[dict]],
                     get_providers_callback: Callable[[], List[dict]],
                     update_item_callback: Optional[Callable[[int, str, str], None]] = None,
                     delete_item_callback: Optional[Callable[[int], None]] = None,
                     clear_items_callback: Optional[Callable[[], None]] = None,
                     add_item_callback: Optional[Callable[[str, str], None]] = None) -> None:
        """Set callback functions."""
        self.export_callback = export_callback
        self.run_template_callback = run_template_callback
        self.get_items_callback = get_items_callback
        self.get_templates_callback = get_templates_callback
        self.get_providers_callback = get_providers_callback
        self.update_item_callback = update_item_callback
        self.delete_item_callback = delete_item_callback
        self.clear_items_callback = clear_items_callback
        self.add_item_callback = add_item_callback