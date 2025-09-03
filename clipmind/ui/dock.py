"""Dock window UI for ClipMind."""

import logging
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, List, Optional

from ..config import APP_NAME, DOCK_HEIGHT, DOCK_WIDTH, STATE_CAPTURING

logger = logging.getLogger(__name__)


class DockWindow:
    """Main dock window for ClipMind."""
    
    def __init__(self, root: tk.Tk) -> None:
        """Initialize dock window."""
        self.root = root
        self.root.title(f"{APP_NAME} Dock")
        self.root.geometry(f"{DOCK_WIDTH}x{DOCK_HEIGHT}")
        self.root.attributes("-topmost", True)
        
        # Callbacks (to be set by main app)
        self.toggle_callback: Optional[Callable[[], None]] = None
        self.review_callback: Optional[Callable[[], None]] = None
        self.capture_callback: Optional[Callable[[], None]] = None
        self.templates_callback: Optional[Callable[[], None]] = None
        self.settings_callback: Optional[Callable[[], None]] = None
        self.clear_callback: Optional[Callable[[], None]] = None
        self.delete_item_callback: Optional[Callable[[int], None]] = None
        self.update_item_callback: Optional[Callable[[int, str, str], None]] = None
        self.add_item_callback: Optional[Callable[[str, str], None]] = None
        
        # UI variables
        self.state_var = tk.StringVar(value="State: IDLE")
        self.count_var = tk.StringVar(value="Items: 0 (session: —)")
        self.hotkey_var = tk.StringVar(value="Global hotkeys: registering…")
        
        # Store item IDs for deletion
        self.item_ids: List[int] = []
        
        # Inline editing variables
        self.editing_index: Optional[int] = None
        self.edit_entry: Optional[tk.Entry] = None
        self.is_adding_new: bool = False
        
        self._build_ui()
        self._position_bottom_right()
    
    def _build_ui(self) -> None:
        """Build the dock window UI."""
        container = ttk.Frame(self.root, padding=10)
        container.pack(fill="both", expand=True)
        
        # Header
        ttk.Label(container, text=APP_NAME, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(container, textvariable=self.state_var).pack(anchor="w")
        ttk.Label(container, textvariable=self.count_var, padding=(0, 4)).pack(anchor="w")
        
        # Main buttons
        btn_frame = ttk.Frame(container)
        btn_frame.pack(fill="x", pady=(6, 6))
        
        self.toggle_btn = ttk.Button(
            btn_frame, text="Start (Ctrl+Alt+A)", command=self._on_toggle
        )
        self.toggle_btn.pack(side="left", expand=True, fill="x")
        
        ttk.Button(
            btn_frame, text="Review", command=self._on_review
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        
        # Action buttons
        action_frame = ttk.Frame(container)
        action_frame.pack(fill="x", pady=(0, 6))
        
        ttk.Button(
            action_frame, text="Capture Now", command=self._on_capture
        ).pack(side="left", expand=True, fill="x")
        
        ttk.Button(
            action_frame, text="Templates", command=self._on_templates
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        
        ttk.Button(
            action_frame, text="Settings", command=self._on_settings
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        
        # Clear, Add, and Delete buttons
        clear_frame = ttk.Frame(container)
        clear_frame.pack(fill="x", pady=(6, 0))
        
        ttk.Button(
            clear_frame, text="Clear All Items", command=self._on_clear
        ).pack(side="left", expand=True, fill="x")
        
        ttk.Button(
            clear_frame, text="Add", command=self._on_add_new
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        
        ttk.Button(
            clear_frame, text="Delete", command=self._on_delete_selected
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))
        
        # Separator
        ttk.Separator(container).pack(fill="x", pady=6)
        
        # Recent captures list
        ttk.Label(container, text="Recent Captures:").pack(anchor="w")
        
        # Create frame for listbox with scrollbars
        list_frame = ttk.Frame(container)
        list_frame.pack(fill="both", expand=True)
        
        # Create listbox with horizontal scrolling enabled
        self.recent_list = tk.Listbox(
            list_frame, 
            height=12, 
            activestyle="dotbox",
            xscrollcommand=lambda *args: h_scrollbar.set(*args)
        )
        
        # Create horizontal scrollbar
        h_scrollbar = ttk.Scrollbar(list_frame, orient="horizontal", command=self.recent_list.xview)
        
        # Pack listbox and scrollbar
        self.recent_list.pack(side="top", fill="both", expand=True)
        h_scrollbar.pack(side="bottom", fill="x")
        
        # Bind events
        self.recent_list.bind("<Delete>", self._on_delete_item)
        self.recent_list.bind("<KeyPress-Delete>", self._on_delete_item)
        self.recent_list.bind("<Double-Button-1>", self._on_double_click)
        self.recent_list.bind("<Button-1>", self._on_single_click)
        self.recent_list.bind("<Button-3>", self._on_right_click)  # Right-click context menu
        
        # Hotkey status
        ttk.Label(container, textvariable=self.hotkey_var).pack(anchor="w", pady=(6, 0))
    
    def _position_bottom_right(self) -> None:
        """Position window at bottom-right of screen."""
        self.root.update_idletasks()
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        
        x = screen_width - DOCK_WIDTH - 20
        y = screen_height - DOCK_HEIGHT - 60
        
        self.root.geometry(f"{DOCK_WIDTH}x{DOCK_HEIGHT}+{x}+{y}")
    
    def update_state(self, state: str, session_id: Optional[int] = None, item_count: int = 0) -> None:
        """Update state display."""
        self.state_var.set(f"State: {state}")
        
        if session_id:
            self.count_var.set(f"Items: {item_count} (session: {session_id})")
        else:
            self.count_var.set("Items: 0 (session: —)")
        
        # Update toggle button text
        if state == STATE_CAPTURING:
            self.toggle_btn.configure(text="Stop (Ctrl+Alt+A)")
        else:
            self.toggle_btn.configure(text="Start (Ctrl+Alt+A)")
    
    def update_hotkey_status(self, registered_hotkeys: List[str]) -> None:
        """Update hotkey status display."""
        if registered_hotkeys:
            status = "Global hotkeys: " + ", ".join(registered_hotkeys)
        else:
            status = "Global hotkeys: (not registered)"
        
        self.hotkey_var.set(status)
    
    def update_recent_items(self, items: List[str]) -> None:
        """Update recent items list."""
        self.recent_list.delete(0, tk.END)
        for item in items:
            # Replace newlines with spaces for single-line display
            display_text = item.replace("\n", " ").replace("\r", " ")
            self.recent_list.insert(tk.END, display_text)
    
    def update_recent_items_with_ids(self, items: List[dict]) -> None:
        """Update recent items list with item IDs for deletion."""
        self.recent_list.delete(0, tk.END)
        self.item_ids.clear()
        
        for item in items:
            item_id = item.get("id", 0)
            content = item.get("content", "")
            
            # Replace newlines with spaces for single-line display
            display_text = content.replace("\n", " ").replace("\r", " ")
            
            self.recent_list.insert(tk.END, display_text)
            self.item_ids.append(item_id)
    
    def show_toast(self, message: str) -> None:
        """Show a toast-like message (using messagebox for simplicity)."""
        # In a full implementation, this could be a temporary overlay
        messagebox.showinfo(APP_NAME, message)
    
    def show_error(self, message: str) -> None:
        """Show error message."""
        messagebox.showerror(APP_NAME, message)
    
    def ask_yes_no(self, message: str) -> bool:
        """Show yes/no dialog."""
        return messagebox.askyesno(APP_NAME, message)
    
    def set_callbacks(self, toggle: Callable[[], None], review: Callable[[], None],
                     capture: Callable[[], None], templates: Callable[[], None],
                     settings: Callable[[], None], clear: Optional[Callable[[], None]] = None,
                     delete_item: Optional[Callable[[int], None]] = None,
                     update_item: Optional[Callable[[int, str, str], None]] = None,
                     add_item: Optional[Callable[[str, str], None]] = None) -> None:
        """Set callback functions for UI actions."""
        self.toggle_callback = toggle
        self.review_callback = review
        self.capture_callback = capture
        self.templates_callback = templates
        self.settings_callback = settings
        self.clear_callback = clear
        self.delete_item_callback = delete_item
        self.update_item_callback = update_item
        self.add_item_callback = add_item
    
    def _on_toggle(self) -> None:
        """Handle toggle button click."""
        if self.toggle_callback:
            self.toggle_callback()
    
    def _on_review(self) -> None:
        """Handle review button click."""
        if self.review_callback:
            self.review_callback()
    
    def _on_capture(self) -> None:
        """Handle capture button click."""
        if self.capture_callback:
            self.capture_callback()
    
    def _on_templates(self) -> None:
        """Handle templates button click."""
        if self.templates_callback:
            self.templates_callback()
    
    def _on_settings(self) -> None:
        """Handle settings button click."""
        if self.settings_callback:
            self.settings_callback()
    
    def _on_clear(self) -> None:
        """Handle clear button click."""
        if self.clear_callback:
            self.clear_callback()
    
    def _on_delete_item(self, event) -> None:
        """Handle delete key press on recent items list."""
        selection = self.recent_list.curselection()
        if not selection or not self.delete_item_callback:
            return
        
        selected_index = selection[0]
        if selected_index < len(self.item_ids):
            item_id = self.item_ids[selected_index]
            try:
                self.delete_item_callback(item_id)
            except Exception as e:
                logger.error(f"Failed to delete item {item_id}: {e}")
                self.show_error(f"Failed to delete item: {e}")
    
    def _on_delete_selected(self) -> None:
        """Handle delete button click."""
        selection = self.recent_list.curselection()
        if not selection:
            return
        
        # Create a fake event to reuse the delete logic
        class FakeEvent:
            pass
        
        self._on_delete_item(FakeEvent())
    
    def _on_add_new(self) -> None:
        """Handle add button click - create new empty row for editing."""
        if self.editing_index is not None:
            self._finish_editing()
        
        # Add a temporary empty item to the list
        self.recent_list.insert(tk.END, "")
        self.item_ids.append(-1)  # Use -1 to indicate new item
        
        # Start editing the new item
        new_index = self.recent_list.size() - 1
        self.is_adding_new = True
        self._start_editing(new_index)
    
    def _on_single_click(self, event) -> None:
        """Handle single click - finish editing if active."""
        if self.editing_index is not None:
            self._finish_editing()
    
    def _on_right_click(self, event) -> None:
        """Handle right-click to show context menu."""
        # Select the item under the cursor
        index = self.recent_list.nearest(event.y)
        if index >= 0 and index < self.recent_list.size():
            self.recent_list.selection_clear(0, tk.END)
            self.recent_list.selection_set(index)
            
            # Create context menu
            context_menu = tk.Menu(self.root, tearoff=0)
            context_menu.add_command(label="Edit", command=lambda: self._open_edit_dialog(index))
            context_menu.add_separator()
            context_menu.add_command(label="Delete", command=lambda: self._delete_item_by_index(index))
            
            # Show context menu
            try:
                context_menu.tk_popup(event.x_root, event.y_root)
            finally:
                context_menu.grab_release()
    
    def _open_edit_dialog(self, index: int) -> None:
        """Open edit dialog for the specified item."""
        if index < 0 or index >= len(self.item_ids):
            return
        
        item_id = self.item_ids[index]
        current_text = self.recent_list.get(index)
        
        # Create edit dialog
        dialog = tk.Toplevel(self.root)
        dialog.title("Edit Item")
        dialog.geometry("600x400")
        dialog.transient(self.root)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (600 // 2)
        y = (dialog.winfo_screenheight() // 2) - (400 // 2)
        dialog.geometry(f"600x400+{x}+{y}")
        
        # Main frame
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Label
        ttk.Label(main_frame, text="Edit content:", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 5))
        
        # Button frame - PACK FIRST to reserve space at bottom
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(side="bottom", fill="x", pady=(10, 0))
        
        def save_changes():
            new_text = text_area.get(1.0, tk.END).strip()
            if new_text and self.update_item_callback:
                try:
                    self.update_item_callback(item_id, new_text, "Manual Entry")
                    dialog.destroy()
                except Exception as e:
                    logger.error(f"Failed to update item {item_id}: {e}")
                    self.show_error(f"Failed to update item: {e}")
            else:
                dialog.destroy()
        
        def cancel_changes():
            dialog.destroy()
        
        # Buttons
        ttk.Button(button_frame, text="Save", command=save_changes).pack(side="right", padx=(6, 0))
        ttk.Button(button_frame, text="Cancel", command=cancel_changes).pack(side="right")
        
        # Text area with scrollbars - PACK AFTER buttons to fill remaining space
        text_frame = ttk.Frame(main_frame)
        text_frame.pack(fill="both", expand=True, pady=(0, 10))
        
        text_area = tk.Text(text_frame, wrap=tk.WORD, font=("Consolas", 10))
        v_scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=text_area.yview)
        h_scrollbar = ttk.Scrollbar(text_frame, orient="horizontal", command=text_area.xview)
        text_area.configure(yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set)
        
        # Pack text area and scrollbars
        text_area.grid(row=0, column=0, sticky="nsew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        h_scrollbar.grid(row=1, column=0, sticky="ew")
        
        text_frame.grid_rowconfigure(0, weight=1)
        text_frame.grid_columnconfigure(0, weight=1)
        
        # Insert current text
        text_area.insert(1.0, current_text)
        text_area.focus_set()
    
    def _delete_item_by_index(self, index: int) -> None:
        """Delete item by index (for context menu)."""
        if index < 0 or index >= len(self.item_ids):
            return
        
        item_id = self.item_ids[index]
        if self.delete_item_callback:
            try:
                self.delete_item_callback(item_id)
            except Exception as e:
                logger.error(f"Failed to delete item {item_id}: {e}")
                self.show_error(f"Failed to delete item: {e}")
    
    def _on_double_click(self, event) -> None:
        """Handle double click to start inline editing."""
        selection = self.recent_list.curselection()
        if not selection:
            return
        
        selected_index = selection[0]
        self._start_editing(selected_index)
    
    def _start_editing(self, index: int) -> None:
        """Start inline editing for the specified item."""
        if self.editing_index is not None:
            self._finish_editing()
        
        # Allow editing even for new items (index might equal len(item_ids))
        if index < 0 or index >= self.recent_list.size():
            return
        
        self.editing_index = index
        
        # Get the current text
        current_text = self.recent_list.get(index)
        
        # Get the position and size of the listbox item
        bbox = self.recent_list.bbox(index)
        if not bbox:
            # If bbox fails, try to make the item visible first
            self.recent_list.see(index)
            self.recent_list.update_idletasks()
            bbox = self.recent_list.bbox(index)
            if not bbox:
                return
        
        x, y, width, height = bbox
        
        # Create entry widget for editing with better styling
        self.edit_entry = tk.Entry(
            self.recent_list,
            font=self.recent_list.cget("font")
        )
        
        # Ensure minimum width for empty items
        min_width = max(width, self.recent_list.winfo_width() - 20) if width > 0 else self.recent_list.winfo_width() - 20
        self.edit_entry.place(x=x, y=y, width=min_width, height=height)
        self.edit_entry.insert(0, current_text)
        
        # For new items, don't select all text, just position cursor at end
        if self.is_adding_new:
            self.edit_entry.icursor(tk.END)
        else:
            self.edit_entry.select_range(0, tk.END)
        
        self.edit_entry.focus_set()
        
        # Bind events for finishing editing
        self.edit_entry.bind("<Return>", lambda e: self._finish_editing())
        self.edit_entry.bind("<Escape>", lambda e: self._cancel_editing())
        self.edit_entry.bind("<FocusOut>", lambda e: self._finish_editing())
    
    def _finish_editing(self) -> None:
        """Finish editing and save changes."""
        if self.editing_index is None or not self.edit_entry:
            return
        
        new_text = self.edit_entry.get().strip()
        item_id = self.item_ids[self.editing_index]
        editing_index = self.editing_index
        is_adding = self.is_adding_new
        
        # Clean up the entry widget
        self.edit_entry.destroy()
        self.edit_entry = None
        self.editing_index = None
        self.is_adding_new = False
        
        if is_adding:
            # Handle new item creation
            if new_text:
                # Add new item to database
                if self.add_item_callback:
                    try:
                        self.add_item_callback(new_text, "Manual Entry")
                        # The list will be refreshed by the callback, so we don't need to do anything else
                    except Exception as e:
                        logger.error(f"Failed to add new item: {e}")
                        self.show_error(f"Failed to add item: {e}")
                        # Remove the temporary empty item
                        self.recent_list.delete(editing_index)
                        self.item_ids.pop(editing_index)
            else:
                # Remove the temporary empty item if no text was entered
                self.recent_list.delete(editing_index)
                self.item_ids.pop(editing_index)
        else:
            # Handle existing item update
            if new_text and self.update_item_callback:
                try:
                    # Use "Manual Entry" as default source for edited items
                    self.update_item_callback(item_id, new_text, "Manual Entry")
                except Exception as e:
                    logger.error(f"Failed to update item {item_id}: {e}")
                    self.show_error(f"Failed to update item: {e}")
    
    def _cancel_editing(self) -> None:
        """Cancel editing without saving changes."""
        editing_index = self.editing_index
        is_adding = self.is_adding_new
        
        if self.edit_entry:
            self.edit_entry.destroy()
            self.edit_entry = None
        
        self.editing_index = None
        self.is_adding_new = False
        
        # If we were adding a new item, remove the temporary empty item
        if is_adding and editing_index is not None:
            self.recent_list.delete(editing_index)
            if editing_index < len(self.item_ids):
                self.item_ids.pop(editing_index)