# clipmind.py - LEGACY SINGLE FILE VERSION
# -----------------------------------------------------------------------------
# This file has been refactored into a multi-file package structure.
# Use the new package instead: python -m clipmind.app
# -----------------------------------------------------------------------------
# ClipMind (single-file Python edition)
# - Windows desktop app to capture clipboard snippets into SQLite sessions
# - Global hotkeys:
#     * Ctrl+Alt+A -> start/stop capture session
#     * Ctrl+Win+C -> capture current clipboard text (does NOT suppress copy)
# - UI:
#     * Dock window (bottom-right 320x480): status, recent items, quick actions
#     * Review window (maximized): full list + export (TXT/JSON/Markdown),
#       template run with LLM (OpenAI/Anthropic/Ollama), save responses
# - System tray icon with Show/Hide, Review, Start/Stop, Settings, Exit
# - SQLite persistence (AppData\ClipMind\clipmind.db)
# - Auto-start toggle via HKCU\...\Run
#
# Dependencies:
#   pip install keyboard pyperclip pystray pillow requests psutil
#
# Notes:
# - Global hotkeys may require running PyCharm/this script "as Administrator"
#   to capture keys even when focused on elevated apps.
# - LLM calls require setting provider+keys in Settings. This file keeps things
#   intentionally simple while covering requested behaviors in one .py.
# -----------------------------------------------------------------------------

import os
import sys
import json
import time
import queue
import threading
import sqlite3
import datetime
import traceback
import ctypes
import platform
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from dataclasses import dataclass
from typing import List, Optional, Dict, Any, Tuple

# Optional/3rd-party imports (soft-fail with helpful message)
_missing = []
try:
    import keyboard  # global hotkeys
except Exception:
    _missing.append("keyboard")
try:
    import pyperclip  # clipboard text
except Exception:
    _missing.append("pyperclip")
try:
    import pystray  # system tray
    from PIL import Image, ImageDraw
except Exception:
    _missing.append("pystray (and pillow)")
try:
    import requests  # LLM HTTP
except Exception:
    _missing.append("requests")
try:
    import psutil  # to get foreground app (best-effort)
except Exception:
    _missing.append("psutil")

if _missing:
    msg = ("Missing required packages: " + ", ".join(_missing) +
           "\nInstall with: python -m pip install " + " ".join(pkg.split()[0] for pkg in _missing))
    print(msg)
    # We do not exit so the user can still open UI and read the message.
    # Some functions will gracefully degrade.


APP_NAME = "ClipMind"
VERSION = "1.0"
IS_WINDOWS = platform.system().lower() == "windows"

# Paths
def appdata_dir() -> str:
    base = os.environ.get("APPDATA", os.path.expanduser("~"))
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path

DB_PATH = os.path.join(appdata_dir(), "clipmind.db")
ICON_CACHE = os.path.join(appdata_dir(), "tray_icon.png")

# States
STATE_IDLE = "IDLE"
STATE_CAPTURING = "CAPTURING"
STATE_REVIEWING = "REVIEWING"

# Hotkeys
HOTKEY_TOGGLE = "ctrl+alt+a"
HOTKEY_CAPTURE = "ctrl+windows+c"  # best-effort; does not suppress OS behavior

# -----------------------------------------------------------------------------
# DB Layer
# -----------------------------------------------------------------------------
class DB:
    def __init__(self, path: str):
        self.path = path
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _exec(self, sql: str, args: tuple = ()):
        cur = self.conn.cursor()
        cur.execute(sql, args)
        self.conn.commit()
        return cur

    def _init_schema(self):
        # Tables
        self._exec("""
        CREATE TABLE IF NOT EXISTS sessions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          start_time TEXT,
          end_time TEXT,
          status TEXT,
          item_count INTEGER DEFAULT 0
        )
        """)
        self._exec("CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status)")

        self._exec("""
        CREATE TABLE IF NOT EXISTS captured_items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          session_id INTEGER,
          content TEXT,
          source_app TEXT,
          timestamp TEXT,
          item_type TEXT
        )
        """)
        self._exec("CREATE INDEX IF NOT EXISTS idx_items_session ON captured_items(session_id)")
        self._exec("CREATE INDEX IF NOT EXISTS idx_items_ts ON captured_items(timestamp)")

        self._exec("""
        CREATE TABLE IF NOT EXISTS app_settings (
          key TEXT PRIMARY KEY,
          value TEXT,
          updated_at TEXT
        )
        """)

        self._exec("""
        CREATE TABLE IF NOT EXISTS prompt_templates (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT,
          description TEXT,
          content TEXT,
          variables TEXT,
          category TEXT,
          is_favorite INTEGER DEFAULT 0,
          usage_count INTEGER DEFAULT 0,
          created_at TEXT,
          updated_at TEXT
        )
        """)

        self._exec("""
        CREATE TABLE IF NOT EXISTS llm_responses (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          template_id INTEGER,
          session_id INTEGER,
          prompt TEXT,
          response TEXT,
          provider TEXT,
          model TEXT,
          created_at TEXT
        )
        """)

        self._exec("""
        CREATE TABLE IF NOT EXISTS llm_providers (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT,
          type TEXT,
          endpoint TEXT,
          api_key TEXT,
          model TEXT,
          settings TEXT,
          is_active INTEGER DEFAULT 0
        )
        """)

    # Sessions
    def create_session(self) -> int:
        now = datetime.datetime.now().isoformat(timespec="seconds")
        cur = self._exec("INSERT INTO sessions (start_time, status, item_count) VALUES (?, ?, 0)",
                         (now, STATE_CAPTURING))
        return cur.lastrowid

    def close_session(self, session_id: int, final_status=STATE_REVIEWING):
        now = datetime.datetime.now().isoformat(timespec="seconds")
        # Update count
        cnt = self._exec("SELECT COUNT(*) AS c FROM captured_items WHERE session_id=?", (session_id,)).fetchone()["c"]
        self._exec("UPDATE sessions SET end_time=?, status=?, item_count=? WHERE id=?",
                   (now, final_status, cnt, session_id))

    def update_session_status(self, session_id: int, status: str):
        self._exec("UPDATE sessions SET status=? WHERE id=?", (status, session_id))

    def get_session_items(self, session_id: int) -> List[sqlite3.Row]:
        return self._exec("SELECT * FROM captured_items WHERE session_id=? ORDER BY id ASC", (session_id,)).fetchall()

    # Items
    def add_item(self, session_id: int, content: str, source_app: str, item_type="text") -> int:
        now = datetime.datetime.now().isoformat(timespec="seconds")
        cur = self._exec("""INSERT INTO captured_items (session_id, content, source_app, timestamp, item_type)
                            VALUES (?, ?, ?, ?, ?)""",
                         (session_id, content, source_app, now, item_type))
        # bump session counter roughly (will be corrected at close)
        self._exec("UPDATE sessions SET item_count=item_count+1 WHERE id=?", (session_id,))
        return cur.lastrowid

    # Settings
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        row = self._exec("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        now = datetime.datetime.now().isoformat(timespec="seconds")
        if self._exec("SELECT 1 FROM app_settings WHERE key=?", (key,)).fetchone():
            self._exec("UPDATE app_settings SET value=?, updated_at=? WHERE key=?", (value, now, key))
        else:
            self._exec("INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)", (key, value, now))

    # Templates
    def list_templates(self) -> List[sqlite3.Row]:
        return self._exec("SELECT * FROM prompt_templates ORDER BY is_favorite DESC, usage_count DESC, name ASC").fetchall()

    def create_template(self, name, desc, content, variables="", category="", favorite=0):
        now = datetime.datetime.now().isoformat(timespec="seconds")
        self._exec("""INSERT INTO prompt_templates
            (name, description, content, variables, category, is_favorite, usage_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)""",
                   (name, desc, content, variables, category, favorite, now, now))

    def bump_template_usage(self, template_id: int):
        self._exec("UPDATE prompt_templates SET usage_count=usage_count+1, updated_at=? WHERE id=?",
                   (datetime.datetime.now().isoformat(timespec="seconds"), template_id))

    # LLM providers / responses
    def list_providers(self) -> List[sqlite3.Row]:
        return self._exec("SELECT * FROM llm_providers ORDER BY is_active DESC, name ASC").fetchall()

    def upsert_provider(self, name, ptype, endpoint, api_key, model, settings="", is_active=1):
        # Upsert simplified by name
        row = self._exec("SELECT id FROM llm_providers WHERE name=?", (name,)).fetchone()
        if row:
            self._exec("""UPDATE llm_providers SET type=?, endpoint=?, api_key=?, model=?, settings=?, is_active=?
                          WHERE name=?""",
                       (ptype, endpoint, api_key, model, settings, is_active, name))
        else:
            self._exec("""INSERT INTO llm_providers (name, type, endpoint, api_key, model, settings, is_active)
                          VALUES (?, ?, ?, ?, ?, ?, ?)""",
                       (name, ptype, endpoint, api_key, model, settings, is_active))

    def save_llm_response(self, template_id, session_id, prompt, response, provider, model):
        now = datetime.datetime.now().isoformat(timespec="seconds")
        self._exec("""INSERT INTO llm_responses (template_id, session_id, prompt, response, provider, model, created_at)
                      VALUES (?, ?, ?, ?, ?, ?, ?)""",
                   (template_id, session_id, prompt, response, provider, model, now))

# -----------------------------------------------------------------------------
# Utils
# -----------------------------------------------------------------------------
def is_admin() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False

def get_foreground_app() -> str:
    # Best effort using psutil + win32 via ctypes
    if not IS_WINDOWS or 'psutil' in _missing:
        return ""
    try:
        import win32gui  # type: ignore
        import win32process  # type: ignore
        hwnd = win32gui.GetForegroundWindow()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        p = psutil.Process(pid)
        return p.name()
    except Exception:
        return ""

def ensure_startup(enabled: bool):
    # Register/unregister auto-start via HKCU Run
    if not IS_WINDOWS:
        return
    try:
        import winreg  # type: ignore
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS) as key:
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
        print("Startup registration error:", e)

def human_ts(s: str) -> str:
    try:
        dt = datetime.datetime.fromisoformat(s)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return s

def render_icon_png(path: str):
    # Simple 32x32 icon with "CM"
    try:
        img = Image.new("RGBA", (64, 64), (20, 20, 24, 255))
        d = ImageDraw.Draw(img)
        d.ellipse((2, 2, 62, 62), outline=(180, 180, 255, 255), width=3)
        d.text((12, 20), "CM", fill=(220, 220, 255, 255))
        img.save(path)
    except Exception:
        pass

# -----------------------------------------------------------------------------
# LLM Client (very simple; streaming simulated by chunking)
# -----------------------------------------------------------------------------
class LLMClient:
    def __init__(self, db: DB):
        self.db = db
        self.stop_flag = False

    def stop(self):
        self.stop_flag = True

    def _openai_chat(self, endpoint: str, api_key: str, model: str, prompt: str) -> str:
        if 'requests' in _missing:
            return "[requests missing] Cannot call OpenAI."
        try:
            url = endpoint or "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            body = {"model": model or "gpt-4o-mini", "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}
            r = requests.post(url, headers=headers, json=body, timeout=60)
            r.raise_for_status()
            data = r.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            return f"[OpenAI error] {e}"

    def _anthropic(self, endpoint: str, api_key: str, model: str, prompt: str) -> str:
        if 'requests' in _missing:
            return "[requests missing] Cannot call Anthropic."
        try:
            url = endpoint or "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            }
            body = {"model": model or "claude-3-5-sonnet-20240620", "max_tokens": 1000, "messages": [{"role": "user", "content": prompt}]}
            r = requests.post(url, headers=headers, json=body, timeout=60)
            r.raise_for_status()
            data = r.json()
            parts = data.get("content", [])
            texts = []
            for part in parts:
                if isinstance(part, dict) and part.get("type") == "text":
                    texts.append(part.get("text", ""))
            return "\n".join(texts) if texts else json.dumps(data)[:2000]
        except Exception as e:
            return f"[Anthropic error] {e}"

    def _ollama(self, endpoint: str, model: str, prompt: str) -> str:
        if 'requests' in _missing:
            return "[requests missing] Cannot call Ollama."
        try:
            url = endpoint or "http://localhost:11434/api/generate"
            body = {"model": model or "llama3", "prompt": prompt, "stream": False}
            r = requests.post(url, json=body, timeout=120)
            r.raise_for_status()
            data = r.json()
            return data.get("response", "")
        except Exception as e:
            return f"[Ollama error] {e}"

    def run(self, provider_name: str, prompt: str) -> Tuple[str, str]:
        # Returns (provider_model, response_text)
        # Pick first active provider if name empty
        prov = None
        if provider_name:
            prov = self.db._exec("SELECT * FROM llm_providers WHERE name=?", (provider_name,)).fetchone()
        if not prov:
            prov = self.db._exec("SELECT * FROM llm_providers WHERE is_active=1 ORDER BY id ASC LIMIT 1").fetchone()
        if not prov:
            return ("", "[No active LLM provider configured in Settings]")

        ptype = prov["type"] or ""
        endpoint = prov["endpoint"] or ""
        api_key = prov["api_key"] or ""
        model = prov["model"] or ""

        if ptype.lower() == "openai":
            resp = self._openai_chat(endpoint, api_key, model, prompt)
        elif ptype.lower() == "anthropic":
            resp = self._anthropic(endpoint, api_key, model, prompt)
        elif ptype.lower() == "ollama":
            resp = self._ollama(endpoint, model, prompt)
        else:
            resp = f"[Unknown provider type: {ptype}]"

        return (f"{prov['name']}:{model}", resp)

# -----------------------------------------------------------------------------
# Main App
# -----------------------------------------------------------------------------
class ClipMindApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} Dock")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close_request)

        # DB
        self.db = DB(DB_PATH)

        # State
        self.state = STATE_IDLE
        self.current_session_id: Optional[int] = None
        self.recent_items: List[sqlite3.Row] = []
        self.items_lock = threading.Lock()

        # Queues for cross-thread UI updates
        self.ui_queue = queue.Queue()

        # Build UI windows
        self._build_dock_window()
        self.review_win: Optional[tk.Toplevel] = None
        self.settings_win: Optional[tk.Toplevel] = None
        self.templates_win: Optional[tk.Toplevel] = None

        # Place dock bottom-right
        self._move_dock_to_bottom_right(320, 480)

        # System tray
        self.tray_icon = None
        self.tray_thread = None
        self._ensure_tray()

        # Hotkeys
        self.hotkeys_thread = None
        self._ensure_hotkeys()

        # Periodic UI pump
        self._schedule_ui_pump()

        # Admin warning (for global hotkeys in elevated apps)
        if IS_WINDOWS and not is_admin():
            self._toast("Tip: Run PyCharm as Administrator for hotkeys to work in elevated apps.")

    # ---------------- UI Builders ----------------
    def _build_dock_window(self):
        self.root.geometry("320x480")
        self.root.attributes("-topmost", True)

        container = ttk.Frame(self.root, padding=10)
        container.pack(fill="both", expand=True)

        self.state_var = tk.StringVar(value=f"State: {self.state}")
        self.count_var = tk.StringVar(value="Items: 0 (session: —)")
        ttk.Label(container, text=APP_NAME, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(container, textvariable=self.state_var).pack(anchor="w")
        ttk.Label(container, textvariable=self.count_var, padding=(0,4)).pack(anchor="w")

        btns = ttk.Frame(container)
        btns.pack(fill="x", pady=(6,6))
        self.toggle_btn = ttk.Button(btns, text="Start (Ctrl+Alt+A)", command=self.toggle_capture)
        self.toggle_btn.pack(side="left", expand=True, fill="x")
        ttk.Button(btns, text="Review", command=self.open_review).pack(side="left", expand=True, fill="x", padx=(6,0))

        actions = ttk.Frame(container)
        actions.pack(fill="x", pady=(0,6))
        ttk.Button(actions, text="Capture Now", command=self.manual_capture).pack(side="left", expand=True, fill="x")
        ttk.Button(actions, text="Templates", command=self.open_templates).pack(side="left", expand=True, fill="x", padx=(6,0))
        ttk.Button(actions, text="Settings", command=self.open_settings).pack(side="left", expand=True, fill="x", padx=(6,0))

        ttk.Separator(container).pack(fill="x", pady=6)
        ttk.Label(container, text="Recent Captures:").pack(anchor="w")

        self.recent_list = tk.Listbox(container, height=12, activestyle="dotbox")
        self.recent_list.pack(fill="both", expand=True)

        self.active_hotkeys_label = "Global hotkeys: registering…"
        self.hotkey_label = ttk.Label(container, text=self.active_hotkeys_label)
        self.hotkey_label.pack(anchor="w", pady=(6, 0))

    def _move_dock_to_bottom_right(self, w, h):
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = sw - w - 20
        y = sh - h - 60
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _ensure_tray(self):
        # On Linux/WSL: tray needs X/Wayland + a system tray manager
        if 'pystray' in _missing:
            print("Tray disabled: pystray not installed.")
            return

        # Headless/WSL check
        if not IS_WINDOWS:
            display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
            if not display:
                print("Tray disabled: no DISPLAY/Wayland. (WSL/headless)")
                return

        if not os.path.exists(ICON_CACHE):
            render_icon_png(ICON_CACHE)

        try:
            image = Image.open(ICON_CACHE)
        except Exception as e:
            print("Tray icon load failed:", e)
            return

        def on_show(icon, item):
            self.root.after(0, self.show_dock)

        def on_review(icon, item):
            self.root.after(0, self.open_review)

        def on_toggle(icon, item):
            self.root.after(0, self.toggle_capture)

        def on_settings(icon, item):
            self.root.after(0, self.open_settings)

        def on_exit(icon, item):
            self.root.after(0, self.quit)

        try:
            menu = pystray.Menu(
                pystray.MenuItem(f"{APP_NAME} (v{VERSION})", lambda _i, _j: None, enabled=False),
                pystray.MenuItem("Show/Hide Dock", on_show),
                pystray.MenuItem("Open Review", on_review),
                pystray.MenuItem("Start/Stop Capture", on_toggle),
                pystray.MenuItem("Settings", on_settings),
                pystray.MenuItem("Exit", on_exit),
            )
            self.tray_icon = pystray.Icon(APP_NAME, image, APP_NAME, menu)
        except Exception as e:
            print("Tray setup failed:", e)
            return

        def tray_runner():
            try:
                self.tray_icon.run()
            except AssertionError as e:
                # No tray manager (common on Linux without appindicator)
                print("Tray unavailable (no system tray manager):", e)
            except Exception as e:
                print("Tray error:", e)

        self.tray_thread = threading.Thread(target=tray_runner, daemon=True)
        self.tray_thread.start()

    def _ensure_hotkeys(self):
        """Register hotkeys and show helpful guidance if the OS blocks them."""
        used = []
        ok = True

        # 'keyboard' backend (best on Windows)
        if 'keyboard' in _missing:
            ok = False
        else:
            try:
                keyboard.add_hotkey(HOTKEY_TOGGLE, lambda: self.safe_ui(self.toggle_capture))
                used.append(HOTKEY_TOGGLE)
            except Exception as e:
                ok = False
                print("Failed to register toggle hotkey:", e)

            try:
                keyboard.add_hotkey(HOTKEY_CAPTURE, lambda: self.safe_ui(self.auto_capture))
                used.append(HOTKEY_CAPTURE)
            except Exception as e:
                # Special case: Ctrl+Win+C is often blocked by Windows Color Filters
                print("Failed to register capture hotkey:", e)
                # Keep app alive; we’ll show guidance below
                pass

            # Keep the hotkey thread alive
            try:
                threading.Thread(target=keyboard.wait, daemon=True).start()
            except Exception as e:
                ok = False
                print("keyboard.wait() failed:", e)

        # Update label with exactly what registered
        if used:
            self.active_hotkeys_label = "Global hotkeys: " + ", ".join(used)
        else:
            self.active_hotkeys_label = "Global hotkeys: (not registered)"

        if hasattr(self, "hotkey_label"):
            try:
                self.hotkey_label.configure(text=self.active_hotkeys_label)
            except Exception:
                pass

        # Friendly guidance if capture didn’t register
        if HOTKEY_CAPTURE not in used:
            # Tell the user exactly how to free Ctrl+Win+C
            self._toast(
                "Heads up: Ctrl+Win+C is reserved by Windows (Color Filters). "
                "Go to Settings → Accessibility → Color filters and turn off the "
                "keyboard shortcut to let ClipMind use Ctrl+Win+C."
            )

        # If toggle didn’t register or backend missing, fall back to buttons
        if not ok and 'keyboard' in _missing:
            self._toast("Global hotkeys unavailable (keyboard library missing). Use the buttons instead.")
        elif not used:
            self._toast("Global hotkeys not active. Try running ClipMind as Administrator and freeing Ctrl+Win+C.")

    # ---------------- State transitions ----------------
    def toggle_capture(self):
        if self.state != STATE_CAPTURING:
            # Start
            self.current_session_id = self.db.create_session()
            self.state = STATE_CAPTURING
            self._toast("Capture started.")
            self._refresh_dock_header()
            self.toggle_btn.configure(text="Stop (Ctrl+Alt+A)")
        else:
            # Stop -> Reviewing
            if self.current_session_id:
                self.db.close_session(self.current_session_id, final_status=STATE_REVIEWING)
            self.state = STATE_REVIEWING
            self._toast("Capture stopped. Ready to review.")
            self._refresh_dock_header()
            self.toggle_btn.configure(text="Start (Ctrl+Alt+A)")
            self.open_review()

    # Manual capture from current clipboard
    def manual_capture(self):
        if not self._ensure_session():
            return
        text = self._read_clipboard_text()
        if not text.strip():
            self._toast("Clipboard empty (text).")
            return
        src = get_foreground_app()
        self.db.add_item(self.current_session_id, text, src)
        self._toast("Captured from clipboard.")
        self._push_recent(text)

    # Triggered by global hotkey
    def auto_capture(self):
        if self.state != STATE_CAPTURING:
            return
        text = self._read_clipboard_text()
        if not text.strip():
            return
        src = get_foreground_app()
        self.db.add_item(self.current_session_id, text, src)
        self._push_recent(text)

    def _ensure_session(self) -> bool:
        if self.state != STATE_CAPTURING:
            if self.state == STATE_IDLE:
                if messagebox.askyesno(APP_NAME, "No active session. Start capturing now?"):
                    self.toggle_capture()
                else:
                    return False
            else:
                messagebox.showinfo(APP_NAME, "Session is not in CAPTURING state.")
                return False
        if not self.current_session_id:
            self.current_session_id = self.db.create_session()
        return True

    # ---------------- Review window ----------------
    def open_review(self):
        if self.review_win and tk.Toplevel.winfo_exists(self.review_win):
            self.review_win.lift()
            return

        self.review_win = tk.Toplevel(self.root)
        self.review_win.title("ClipMind Review")
        try:
            self.review_win.state("zoomed")  # maximize
        except Exception:
            # fallback to full geometry
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.review_win.geometry(f"{sw}x{sh}+0+0")
        self.review_win.protocol("WM_DELETE_WINDOW", lambda: self.review_win.destroy())

        top = ttk.Frame(self.review_win, padding=10)
        top.pack(fill="both", expand=True)

        hdr = ttk.Frame(top)
        hdr.pack(fill="x")
        ttk.Label(hdr, text="Review Captured Items", font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Button(hdr, text="Export", command=self.export_dialog).pack(side="right", padx=(6,0))
        ttk.Button(hdr, text="Close", command=self.review_win.destroy).pack(side="right")

        # Items Tree
        self.items_tree = ttk.Treeview(top, columns=("ts","src","content"), show="headings")
        self.items_tree.heading("ts", text="Timestamp")
        self.items_tree.heading("src", text="Source App")
        self.items_tree.heading("content", text="Content")
        self.items_tree.column("ts", width=160, anchor="w")
        self.items_tree.column("src", width=160, anchor="w")
        self.items_tree.column("content", width=800, anchor="w")
        self.items_tree.pack(fill="both", expand=True, pady=(8,8))

        # Templates/LLM row
        tmpl_row = ttk.Frame(top)
        tmpl_row.pack(fill="x", pady=(4,0))
        ttk.Label(tmpl_row, text="Template:").pack(side="left")
        self.template_combo = ttk.Combobox(tmpl_row, state="readonly", width=40, values=[
            # will be loaded from DB
        ])
        self.template_combo.pack(side="left", padx=(6,6))
        ttk.Button(tmpl_row, text="Run", command=self.run_template).pack(side="left")

        ttk.Label(tmpl_row, text="Provider:").pack(side="left", padx=(12,0))
        self.provider_combo = ttk.Combobox(tmpl_row, state="readonly", width=24)
        self.provider_combo.pack(side="left", padx=(6,6))

        ttk.Button(tmpl_row, text="Save Response", command=self.save_response).pack(side="left")
        ttk.Button(tmpl_row, text="Export Response", command=self.export_response).pack(side="left", padx=(6,0))

        # Response box
        ttk.Label(top, text="LLM Response:").pack(anchor="w", pady=(8,0))
        self.response_text = tk.Text(top, height=10, wrap="word")
        self.response_text.pack(fill="x", expand=False)

        self._load_review_data()

    def _load_review_data(self):
        self.items_tree.delete(*self.items_tree.get_children())
        session_id = self.current_session_id
        if not session_id:
            # Show latest finished session if exists
            row = self.db._exec("SELECT id FROM sessions ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                session_id = row["id"]
        if not session_id:
            return
        items = self.db.get_session_items(session_id)
        for it in items:
            self.items_tree.insert("", "end", values=(human_ts(it["timestamp"]), it["source_app"], it["content"][:500]))
        # templates
        tmpls = self.db.list_templates()
        self.template_combo["values"] = [f"{t['id']}: {t['name']}" for t in tmpls]
        # providers
        provs = self.db.list_providers()
        self.provider_combo["values"] = [p["name"] for p in provs]
        if provs:
            self.provider_combo.set(provs[0]["name"])

    def export_dialog(self):
        if not self.current_session_id:
            messagebox.showinfo(APP_NAME, "No session to export.")
            return
        fmt = tk.simpledialog.askstring(APP_NAME, "Export format? (txt/json/md)", initialvalue="md")
        if not fmt:
            return
        fmt = fmt.lower().strip()
        if fmt not in ("txt","json","md","markdown"):
            messagebox.showerror(APP_NAME, "Unsupported format.")
            return
        self._export_session(fmt)

    def _export_session(self, fmt: str):
        sid = self.current_session_id
        if not sid:
            return
        items = self.db.get_session_items(sid)
        default = f"session_{sid}.{('md' if fmt in ('md','markdown') else fmt)}"
        path = filedialog.asksaveasfilename(title="Save Export", defaultextension=f".{fmt}", initialfile=default)
        if not path:
            return
        if fmt == "json":
            out = [dict(id=i["id"], timestamp=i["timestamp"], source_app=i["source_app"], content=i["content"], item_type=i["item_type"]) for i in items]
            with open(path, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
        elif fmt == "txt":
            with open(path, "w", encoding="utf-8") as f:
                for i in items:
                    f.write(f"[{human_ts(i['timestamp'])}] ({i['source_app']})\n{i['content']}\n\n")
        else:  # md
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# ClipMind Session {sid}\n\n")
                for i in items:
                    f.write(f"## {human_ts(i['timestamp'])} — `{i['source_app']}`\n\n")
                    f.write(i["content"] + "\n\n")
        self._toast(f"Exported to {os.path.basename(path)}")

    # ---------------- Templates window ----------------
    def open_templates(self):
        if self.templates_win and tk.Toplevel.winfo_exists(self.templates_win):
            self.templates_win.lift()
            return
        self.templates_win = tk.Toplevel(self.root)
        self.templates_win.title("Templates")
        self.templates_win.geometry("800x500")
        self.templates_win.protocol("WM_DELETE_WINDOW", lambda: self.templates_win.destroy())

        top = ttk.Frame(self.templates_win, padding=10)
        top.pack(fill="both", expand=True)

        # List
        self.tmpl_tree = ttk.Treeview(top, columns=("id","name","category","favorite","usage"), show="headings")
        for c, title, w in [("id","ID",60), ("name","Name",280), ("category","Category",140), ("favorite","★",40), ("usage","Usage",80)]:
            self.tmpl_tree.heading(c, text=title)
            self.tmpl_tree.column(c, width=w, anchor="w")
        self.tmpl_tree.pack(fill="both", expand=True)

        # Editor
        editor = ttk.Frame(top)
        editor.pack(fill="x", pady=(8,0))
        self.t_name = tk.StringVar()
        self.t_cat = tk.StringVar()
        self.t_fav = tk.BooleanVar(value=False)
        ttk.Label(editor, text="Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(editor, textvariable=self.t_name, width=30).grid(row=0, column=1, sticky="we", padx=(6,12))
        ttk.Label(editor, text="Category").grid(row=0, column=2, sticky="w")
        ttk.Entry(editor, textvariable=self.t_cat, width=20).grid(row=0, column=3, sticky="we", padx=(6,12))
        ttk.Checkbutton(editor, text="Favorite", variable=self.t_fav).grid(row=0, column=4, sticky="w")

        ttk.Label(editor, text="Content (use {copied_list}, {item_count}, {session_date}, {source_apps})").grid(row=1, column=0, columnspan=5, sticky="w", pady=(8,0))
        self.t_content = tk.Text(editor, height=8, wrap="word")
        self.t_content.grid(row=2, column=0, columnspan=5, sticky="nsew")
        editor.grid_columnconfigure(1, weight=1)
        editor.grid_rowconfigure(2, weight=1)

        btns = ttk.Frame(top)
        btns.pack(fill="x", pady=(6,0))
        ttk.Button(btns, text="Add Template", command=self._add_template).pack(side="left")
        ttk.Button(btns, text="Refresh", command=self._load_templates).pack(side="left", padx=(6,0))

        self._load_templates()

    def _add_template(self):
        name = self.t_name.get().strip()
        content = self.t_content.get("1.0", "end").strip()
        cat = self.t_cat.get().strip()
        fav = 1 if self.t_fav.get() else 0
        if not name or not content:
            self._toast("Name and content required.")
            return
        self.db.create_template(name, "", content, variables="copied_list,item_count,session_date,source_apps", category=cat, favorite=fav)
        self._toast("Template added.")
        self._load_templates()

    def _load_templates(self):
        if not (self.templates_win and tk.Toplevel.winfo_exists(self.templates_win)):
            return
        self.tmpl_tree.delete(*self.tmpl_tree.get_children())
        for t in self.db.list_templates():
            self.tmpl_tree.insert("", "end", values=(t["id"], t["name"], t["category"], "★" if t["is_favorite"] else "", t["usage_count"]))

    # ---------------- Settings window ----------------
    def open_settings(self):
        if self.settings_win and tk.Toplevel.winfo_exists(self.settings_win):
            self.settings_win.lift()
            return
        self.settings_win = tk.Toplevel(self.root)
        self.settings_win.title("Settings")
        self.settings_win.geometry("700x420")
        self.settings_win.protocol("WM_DELETE_WINDOW", lambda: self.settings_win.destroy())

        fr = ttk.Frame(self.settings_win, padding=10)
        fr.pack(fill="both", expand=True)

        # Auto-start
        self.autostart_var = tk.BooleanVar(value=(self.db.get_setting("autostart","0") == "1"))
        ttk.Checkbutton(fr, text="Start with Windows", variable=self.autostart_var, command=self._apply_autostart).grid(row=0, column=0, sticky="w")

        # Providers config (simple upsert by name)
        ttk.Label(fr, text="LLM Provider Name").grid(row=1, column=0, sticky="w", pady=(12,0))
        self.p_name = tk.StringVar(value="openai")
        ttk.Entry(fr, textvariable=self.p_name, width=18).grid(row=1, column=1, sticky="w", padx=(6,12))

        ttk.Label(fr, text="Type (openai/anthropic/ollama)").grid(row=2, column=0, sticky="w")
        self.p_type = tk.StringVar(value="openai")
        ttk.Entry(fr, textvariable=self.p_type, width=18).grid(row=2, column=1, sticky="w", padx=(6,12))

        ttk.Label(fr, text="Endpoint").grid(row=3, column=0, sticky="w")
        self.p_endpoint = tk.StringVar(value="")
        ttk.Entry(fr, textvariable=self.p_endpoint, width=54).grid(row=3, column=1, columnspan=3, sticky="we", padx=(6,12))

        ttk.Label(fr, text="API Key").grid(row=4, column=0, sticky="w")
        self.p_key = tk.StringVar(value=self.db.get_setting("openai_api_key",""))
        ttk.Entry(fr, textvariable=self.p_key, width=54, show="•").grid(row=4, column=1, columnspan=3, sticky="we", padx=(6,12))

        ttk.Label(fr, text="Model").grid(row=5, column=0, sticky="w")
        self.p_model = tk.StringVar(value="gpt-4o-mini")
        ttk.Entry(fr, textvariable=self.p_model, width=24).grid(row=5, column=1, sticky="w", padx=(6,12))

        ttk.Label(fr, text="Settings (JSON)").grid(row=6, column=0, sticky="w")
        self.p_settings = tk.StringVar(value="")
        ttk.Entry(fr, textvariable=self.p_settings, width=54).grid(row=6, column=1, columnspan=3, sticky="we", padx=(6,12))

        ttk.Button(fr, text="Save Provider", command=self._save_provider).grid(row=7, column=1, sticky="w", pady=(8,0))
        ttk.Button(fr, text="Refresh Providers", command=self._refresh_providers_in_review).grid(row=7, column=2, sticky="w", padx=(6,0), pady=(8,0))

        fr.grid_columnconfigure(3, weight=1)

    def _apply_autostart(self):
        val = "1" if self.autostart_var.get() else "0"
        self.db.set_setting("autostart", val)
        ensure_startup(self.autostart_var.get())
        self._toast("Updated Windows startup setting.")

    def _save_provider(self):
        name = self.p_name.get().strip()
        ptype = self.p_type.get().strip()
        endpoint = self.p_endpoint.get().strip()
        key = self.p_key.get().strip()
        model = self.p_model.get().strip()
        settings = self.p_settings.get().strip()
        if not name or not ptype:
            self._toast("Provider name/type required.")
            return
        self.db.upsert_provider(name, ptype, endpoint, key, model, settings, is_active=1)
        if name.lower() == "openai" and key:
            self.db.set_setting("openai_api_key", key)
        self._toast("Provider saved (active).")
        self._refresh_providers_in_review()

    def _refresh_providers_in_review(self):
        if self.review_win and tk.Toplevel.winfo_exists(self.review_win):
            provs = self.db.list_providers()
            self.provider_combo["values"] = [p["name"] for p in provs]
            if provs:
                self.provider_combo.set(provs[0]["name"])

    # ---------------- Template execution ----------------
    def run_template(self):
        if not (self.review_win and tk.Toplevel.winfo_exists(self.review_win)):
            return
        sel = self.template_combo.get().strip()
        if not sel:
            self._toast("Select a template.")
            return
        try:
            tid = int(sel.split(":")[0])
        except Exception:
            self._toast("Invalid template selection.")
            return
        tmpl = self.db._exec("SELECT * FROM prompt_templates WHERE id=?", (tid,)).fetchone()
        if not tmpl:
            self._toast("Template not found.")
            return

        # Build variables
        sid = self.current_session_id
        if not sid:
            self._toast("No current session.")
            return
        items = self.db.get_session_items(sid)
        copied_list = [i["content"] for i in items]
        item_count = len(copied_list)
        session_date = datetime.datetime.now().strftime("%Y-%m-%d")
        source_apps = ", ".join(sorted({(i["source_app"] or "").strip() for i in items if (i["source_app"] or "").strip()}))

        rendered = (tmpl["content"] or "").format(
            copied_list="\n".join(f"- {x}" for x in copied_list),
            item_count=item_count,
            session_date=session_date,
            source_apps=source_apps
        )

        # Pick provider
        prov_name = self.provider_combo.get().strip() if (self.review_win and tk.Toplevel.winfo_exists(self.review_win)) else ""
        client = LLMClient(self.db)

        def worker():
            try:
                model_id, resp = client.run(prov_name, rendered)
                self.ui_queue.put(("llm_done", (tid, rendered, model_id, resp)))
            except Exception as e:
                self.ui_queue.put(("toast", f"LLM error: {e}"))

        threading.Thread(target=worker, daemon=True).start()
        self.response_text.delete("1.0", "end")
        self.response_text.insert("end", "[Running LLM...]\n")

    def save_response(self):
        if not (self.review_win and tk.Toplevel.winfo_exists(self.review_win)):
            return
        text = self.response_text.get("1.0", "end").strip()
        if not text:
            self._toast("No response to save.")
            return
        sel = self.template_combo.get().strip()
        tid = int(sel.split(":")[0]) if sel else None
        prov = self.provider_combo.get().strip() or ""
        model = "(unknown)"
        # Save prompt+response (we can't reconstruct prompt unless cached in last run)
        # To keep things simple, we store the current response with empty prompt if not cached.
        self.db.save_llm_response(tid, self.current_session_id, "(see template execution)", text, prov, model)
        if tid:
            self.db.bump_template_usage(tid)
        self._toast("Response saved.")

    def export_response(self):
        text = self.response_text.get("1.0", "end").strip()
        if not text:
            self._toast("No response to export.")
            return
        path = filedialog.asksaveasfilename(title="Save LLM Response", defaultextension=".md", initialfile="clipmind_response.md")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        self._toast(f"Response exported to {os.path.basename(path)}")

    # ---------------- Helpers ----------------
    def _read_clipboard_text(self) -> str:
        # Prefer pyperclip
        try:
            if 'pyperclip' not in _missing:
                return pyperclip.paste() or ""
        except Exception:
            pass
        # Fallback to Tk clipboard (can fail if we don't own the clipboard)
        try:
            return self.root.clipboard_get()
        except Exception:
            return ""

    def _push_recent(self, text: str):
        preview = text.strip().splitlines()[0][:80]
        self.recent_list.insert(0, preview)
        # Keep list to ~30 entries
        if self.recent_list.size() > 30:
            self.recent_list.delete(30)
        self._refresh_dock_header()

    def _refresh_dock_header(self):
        sid = self.current_session_id or 0
        # approximate count by UI list when capturing, else DB
        if self.state == STATE_CAPTURING:
            cnt = self.recent_list.size()
        else:
            row = self.db._exec("SELECT item_count FROM sessions WHERE id=?", (sid,)).fetchone() if sid else None
            cnt = row["item_count"] if row else 0
        self.state_var.set(f"State: {self.state}")
        self.count_var.set(f"Items: {cnt} (session: {sid if sid else '—'})")

    def _toast(self, msg: str):
        try:
            self.root.after(10, lambda: messagebox.showinfo(APP_NAME, msg))
        except Exception:
            print(msg)

    # Thread-safe UI caller
    def safe_ui(self, fn, *args, **kwargs):
        self.root.after(0, lambda: fn(*args, **kwargs))

    # UI Queue pump
    def _schedule_ui_pump(self):
        try:
            while True:
                msg = self.ui_queue.get_nowait()
                self._handle_ui_msg(msg)
        except queue.Empty:
            pass
        self.root.after(100, self._schedule_ui_pump)

    def _handle_ui_msg(self, msg):
        kind, payload = msg
        if kind == "toast":
            self._toast(str(payload))
        elif kind == "llm_done":
            tid, prompt, model_id, resp = payload
            # Show response
            if self.review_win and tk.Toplevel.winfo_exists(self.review_win):
                self.response_text.delete("1.0", "end")
                hdr = f"[Provider/Model: {model_id}]\n\n"
                self.response_text.insert("end", hdr + resp)
            # Cache prompt to DB as well (optional)
            self.db.save_llm_response(tid, self.current_session_id, prompt, resp, model_id.split(":")[0] if model_id else "", model_id)
            if tid:
                self.db.bump_template_usage(tid)
            self._toast("LLM completed.")

    # ---------------- App lifecycle ----------------
    def show_dock(self):
        if self.root.state() == "withdrawn":
            self.root.deiconify()
        else:
            self.root.withdraw()

    def on_close_request(self):
        # Hide dock instead of closing; use tray Exit to quit
        self.root.withdraw()

    def quit(self):
        try:
            if self.tray_icon:
                self.tray_icon.stop()
        except Exception:
            pass
        self.root.destroy()

# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------
def main():
    if not IS_WINDOWS:
        print(f"Note: {APP_NAME} running on Linux/WSL — global hotkeys and system tray may be unavailable.")
    try:
        db = DB(DB_PATH)
        ensure_startup(db.get_setting("autostart","0") == "1")
    except Exception:
        pass

    root = tk.Tk()
    style = ttk.Style()
    try:
        style.theme_use("vista")
    except Exception:
        pass
    app = ClipMindApp(root)
    root.mainloop()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        traceback.print_exc()
        input("\n\nAn unexpected error occurred. Press Enter to exit...")
