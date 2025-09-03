"""Templates window UI for ClipMind."""

import logging
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional

from ..config import APP_NAME

logger = logging.getLogger(__name__)


class TemplatesWindow:
    """Templates window for managing prompt templates."""
    
    def __init__(self, parent: tk.Tk) -> None:
        """Initialize templates window."""
        self.parent = parent
        self.window: Optional[tk.Toplevel] = None
        
        # Template form variables
        self.template_name_var = tk.StringVar()
        self.template_desc_var = tk.StringVar()
        self.template_category_var = tk.StringVar()
        self.template_favorite_var = tk.BooleanVar()
        
        # UI elements
        self.templates_tree: Optional[ttk.Treeview] = None
        self.template_content_text: Optional[tk.Text] = None
        self.template_variables_text: Optional[tk.Text] = None
        
        # Callbacks
        self.get_templates_callback: Optional[Callable[[], List[dict]]] = None
        self.save_template_callback: Optional[Callable[[Dict], None]] = None
    
    def show(self) -> None:
        """Show the templates window."""
        if self.window and tk.Toplevel.winfo_exists(self.window):
            self.window.lift()
            return
        
        self._create_window()
        self._refresh_templates()
    
    def _create_window(self) -> None:
        """Create the templates window."""
        self.window = tk.Toplevel(self.parent)
        self.window.title("ClipMind Templates")
        self.window.geometry("900x700")
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # Main container
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Templates list
        list_frame = ttk.LabelFrame(main_frame, text="Templates", padding=10)
        list_frame.pack(fill="both", expand=True)
        
        self.templates_tree = ttk.Treeview(
            list_frame, columns=("description", "category", "usage", "favorite"), show="headings"
        )
        self.templates_tree.heading("#0", text="Name")
        self.templates_tree.heading("description", text="Description")
        self.templates_tree.heading("category", text="Category")
        self.templates_tree.heading("usage", text="Usage Count")
        self.templates_tree.heading("favorite", text="Favorite")
        
        self.templates_tree.column("description", width=300)
        self.templates_tree.column("category", width=100)
        self.templates_tree.column("usage", width=80)
        self.templates_tree.column("favorite", width=80)
        
        self.templates_tree.pack(fill="both", expand=True)
        self.templates_tree.bind("<<TreeviewSelect>>", self._on_template_select)
        
        # Template form
        form_frame = ttk.LabelFrame(main_frame, text="Template Editor", padding=10)
        form_frame.pack(fill="both", expand=True, pady=(10, 0))
        
        # Basic info row
        info_frame = ttk.Frame(form_frame)
        info_frame.pack(fill="x", pady=(0, 10))
        
        ttk.Label(info_frame, text="Name:").grid(row=0, column=0, sticky="w", padx=(0, 5))
        ttk.Entry(info_frame, textvariable=self.template_name_var, width=25).grid(
            row=0, column=1, sticky="ew", padx=(0, 10)
        )
        
        ttk.Label(info_frame, text="Category:").grid(row=0, column=2, sticky="w", padx=(0, 5))
        ttk.Entry(info_frame, textvariable=self.template_category_var, width=15).grid(
            row=0, column=3, sticky="ew", padx=(0, 10)
        )
        
        ttk.Checkbutton(
            info_frame, text="Favorite", variable=self.template_favorite_var
        ).grid(row=0, column=4, sticky="w")
        
        info_frame.columnconfigure(1, weight=2)
        info_frame.columnconfigure(3, weight=1)
        
        # Description
        ttk.Label(form_frame, text="Description:").pack(anchor="w")
        ttk.Entry(form_frame, textvariable=self.template_desc_var).pack(
            fill="x", pady=(0, 10)
        )
        
        # Content and variables in columns
        content_frame = ttk.Frame(form_frame)
        content_frame.pack(fill="both", expand=True)
        
        # Template content
        content_left = ttk.Frame(content_frame)
        content_left.pack(side="left", fill="both", expand=True, padx=(0, 5))
        
        ttk.Label(content_left, text="Template Content:").pack(anchor="w")
        self.template_content_text = tk.Text(content_left, height=8, wrap=tk.WORD)
        content_scroll = ttk.Scrollbar(content_left, orient="vertical", command=self.template_content_text.yview)
        self.template_content_text.configure(yscrollcommand=content_scroll.set)
        
        self.template_content_text.pack(side="left", fill="both", expand=True)
        content_scroll.pack(side="right", fill="y")
        
        # Variables
        vars_right = ttk.Frame(content_frame)
        vars_right.pack(side="right", fill="both", expand=True, padx=(5, 0))
        
        ttk.Label(vars_right, text="Variables (JSON):").pack(anchor="w")
        self.template_variables_text = tk.Text(vars_right, height=8, wrap=tk.WORD)
        vars_scroll = ttk.Scrollbar(vars_right, orient="vertical", command=self.template_variables_text.yview)
        self.template_variables_text.configure(yscrollcommand=vars_scroll.set)
        
        self.template_variables_text.pack(side="left", fill="both", expand=True)
        vars_scroll.pack(side="right", fill="y")
        
        # Buttons
        btn_frame = ttk.Frame(form_frame)
        btn_frame.pack(fill="x", pady=(10, 0))
        
        ttk.Button(btn_frame, text="Save Template", command=self._on_save_template).pack(side="left")
        ttk.Button(btn_frame, text="Clear Form", command=self._clear_template_form).pack(
            side="left", padx=(10, 0)
        )
        ttk.Button(btn_frame, text="Close", command=self._on_close).pack(side="right")
        
        # Add some default template examples
        self._add_default_templates()
    
    def _add_default_templates(self) -> None:
        """Add some default template examples."""
        default_content = """Analyze the following captured text and provide insights:

                {captured_text}

                Please provide:
                1. Summary of key points
                2. Action items (if any)
                3. Important details to remember"""
        
        self.template_content_text.insert(1.0, default_content)
        
        default_variables = """{"captured_text": "Text from clipboard captures"}"""
        self.template_variables_text.insert(1.0, default_variables)
    
    def _refresh_templates(self) -> None:
        """Refresh templates tree."""
        if not self.templates_tree or not self.get_templates_callback:
            return
        
        # Clear existing items
        for item in self.templates_tree.get_children():
            self.templates_tree.delete(item)
        
        # Add templates
        templates = self.get_templates_callback()
        for template in templates:
            self.templates_tree.insert("", "end", text=template["name"], values=(
                template["description"],
                template["category"] or "",
                template["usage_count"],
                "Yes" if template["is_favorite"] else "No"
            ))
    
    def _on_template_select(self, event: tk.Event) -> None:
        """Handle template selection."""
        if not self.templates_tree:
            return
        
        selection = self.templates_tree.selection()
        if not selection:
            return
        
        item = self.templates_tree.item(selection[0])
        template_name = item["text"]
        
        # Find template data
        if self.get_templates_callback:
            templates = self.get_templates_callback()
            for template in templates:
                if template["name"] == template_name:
                    self._load_template_form(template)
                    break
    
    def _load_template_form(self, template: dict) -> None:
        """Load template data into form."""
        self.template_name_var.set(template["name"])
        self.template_desc_var.set(template["description"] or "")
        self.template_category_var.set(template["category"] or "")
        self.template_favorite_var.set(bool(template["is_favorite"]))
        
        if self.template_content_text:
            self.template_content_text.delete(1.0, tk.END)
            self.template_content_text.insert(1.0, template["content"] or "")
        
        if self.template_variables_text:
            self.template_variables_text.delete(1.0, tk.END)
            self.template_variables_text.insert(1.0, template["variables"] or "{}")
    
    def _clear_template_form(self) -> None:
        """Clear template form."""
        self.template_name_var.set("")
        self.template_desc_var.set("")
        self.template_category_var.set("")
        self.template_favorite_var.set(False)
        
        if self.template_content_text:
            self.template_content_text.delete(1.0, tk.END)
        
        if self.template_variables_text:
            self.template_variables_text.delete(1.0, tk.END)
            self.template_variables_text.insert(1.0, "{}")
    
    def _on_save_template(self) -> None:
        """Handle save template button."""
        if not self.save_template_callback:
            return
        
        # Validate required fields
        if not self.template_name_var.get():
            messagebox.showerror("Validation Error", "Template name is required")
            return
        
        content = ""
        variables = "{}"
        
        if self.template_content_text:
            content = self.template_content_text.get(1.0, tk.END).strip()
        
        if self.template_variables_text:
            variables = self.template_variables_text.get(1.0, tk.END).strip()
        
        template_data = {
            "name": self.template_name_var.get(),
            "description": self.template_desc_var.get(),
            "content": content,
            "variables": variables,
            "category": self.template_category_var.get(),
            "is_favorite": self.template_favorite_var.get()
        }
        
        try:
            self.save_template_callback(template_data)
            self._refresh_templates()
            messagebox.showinfo("Success", "Template saved successfully")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save template: {e}")
    
    def _on_close(self) -> None:
        """Handle window close."""
        if self.window:
            self.window.destroy()
            self.window = None
    
    def set_callbacks(self, get_templates: Callable[[], List[dict]],
                     save_template: Callable[[Dict], None]) -> None:
        """Set callback functions."""
        self.get_templates_callback = get_templates
        self.save_template_callback = save_template