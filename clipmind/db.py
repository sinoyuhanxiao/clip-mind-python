"""Database layer for ClipMind using SQLite."""

import sqlite3
from typing import List, Optional

from .config import STATE_CAPTURING, STATE_REVIEWING
from .utils import get_current_timestamp


class Database:
    """SQLite database manager for ClipMind."""
    
    def __init__(self, db_path: str) -> None:
        """Initialize database connection and create schema."""
        self.path = db_path
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
    
    def _execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        """Execute SQL statement and commit changes."""
        cursor = self.conn.cursor()
        cursor.execute(sql, args)
        self.conn.commit()
        return cursor
    
    def _init_schema(self) -> None:
        """Create database tables and indexes."""
        # Sessions table
        self._execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time TEXT,
                end_time TEXT,
                status TEXT,
                item_count INTEGER DEFAULT 0
            )
        """)
        self._execute("CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status)")
        
        # Captured items table
        self._execute("""
            CREATE TABLE IF NOT EXISTS captured_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                content TEXT,
                source_app TEXT,
                timestamp TEXT,
                item_type TEXT
            )
        """)
        self._execute("CREATE INDEX IF NOT EXISTS idx_items_session ON captured_items(session_id)")
        self._execute("CREATE INDEX IF NOT EXISTS idx_items_ts ON captured_items(timestamp)")
        
        # Application settings table
        self._execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT
            )
        """)
        
        # Prompt templates table
        self._execute("""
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
        
        # LLM responses table
        self._execute("""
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
        
        # LLM providers table
        self._execute("""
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
    
    # Session management
    def create_session(self) -> int:
        """Create a new capture session."""
        now = get_current_timestamp()
        cursor = self._execute(
            "INSERT INTO sessions (start_time, status, item_count) VALUES (?, ?, 0)",
            (now, STATE_CAPTURING)
        )
        return cursor.lastrowid
    
    def close_session(self, session_id: int, final_status: str = STATE_REVIEWING) -> None:
        """Close a session and update its final status."""
        now = get_current_timestamp()
        # Update item count
        count_result = self._execute(
            "SELECT COUNT(*) AS c FROM captured_items WHERE session_id=?", 
            (session_id,)
        ).fetchone()
        count = count_result["c"] if count_result else 0
        
        self._execute(
            "UPDATE sessions SET end_time=?, status=?, item_count=? WHERE id=?",
            (now, final_status, count, session_id)
        )
    
    def update_session_status(self, session_id: int, status: str) -> None:
        """Update session status."""
        self._execute("UPDATE sessions SET status=? WHERE id=?", (status, session_id))
    
    def get_session_items(self, session_id: int) -> List[sqlite3.Row]:
        """Get all items for a specific session."""
        return self._execute(
            "SELECT * FROM captured_items WHERE session_id=? ORDER BY id ASC", 
            (session_id,)
        ).fetchall()
    
    def update_item(self, item_id: int, content: str, source_app: str) -> None:
        """Update an existing captured item."""
        self._execute(
            "UPDATE captured_items SET content=?, source_app=? WHERE id=?",
            (content, source_app, item_id)
        )
    
    def delete_item(self, item_id: int) -> None:
        """Delete a captured item."""
        # Get session_id before deleting
        item = self._execute("SELECT session_id FROM captured_items WHERE id=?", (item_id,)).fetchone()
        if item:
            session_id = item["session_id"]
            self._execute("DELETE FROM captured_items WHERE id=?", (item_id,))
            # Update session item count
            self._execute(
                "UPDATE sessions SET item_count=item_count-1 WHERE id=? AND item_count > 0", 
                (session_id,)
            )
    
    def clear_session_items(self, session_id: int) -> None:
        """Clear all items from a session."""
        self._execute("DELETE FROM captured_items WHERE session_id=?", (session_id,))
        self._execute("UPDATE sessions SET item_count=0 WHERE id=?", (session_id,))
    
    # Item management
    def add_item(self, session_id: int, content: str, source_app: str, item_type: str = "text") -> int:
        """Add a new captured item to a session."""
        now = get_current_timestamp()
        cursor = self._execute(
            """INSERT INTO captured_items (session_id, content, source_app, timestamp, item_type)
               VALUES (?, ?, ?, ?, ?)""",
            (session_id, content, source_app, now, item_type)
        )
        # Update session item count
        self._execute(
            "UPDATE sessions SET item_count=item_count+1 WHERE id=?", 
            (session_id,)
        )
        return cursor.lastrowid
    
    # Settings management
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Get application setting value."""
        row = self._execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
    
    def set_setting(self, key: str, value: str) -> None:
        """Set application setting value."""
        now = get_current_timestamp()
        existing = self._execute("SELECT 1 FROM app_settings WHERE key=?", (key,)).fetchone()
        
        if existing:
            self._execute(
                "UPDATE app_settings SET value=?, updated_at=? WHERE key=?", 
                (value, now, key)
            )
        else:
            self._execute(
                "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)", 
                (key, value, now)
            )
    
    # Template management
    def list_templates(self) -> List[sqlite3.Row]:
        """Get all prompt templates ordered by favorites and usage."""
        return self._execute(
            "SELECT * FROM prompt_templates ORDER BY is_favorite DESC, usage_count DESC, name ASC"
        ).fetchall()
    
    def create_template(self, name: str, description: str, content: str, 
                       variables: str = "", category: str = "", is_favorite: int = 0) -> None:
        """Create a new prompt template."""
        now = get_current_timestamp()
        self._execute(
            """INSERT INTO prompt_templates
               (name, description, content, variables, category, is_favorite, usage_count, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)""",
            (name, description, content, variables, category, is_favorite, now, now)
        )
    
    def increment_template_usage(self, template_id: int) -> None:
        """Increment template usage count."""
        now = get_current_timestamp()
        self._execute(
            "UPDATE prompt_templates SET usage_count=usage_count+1, updated_at=? WHERE id=?",
            (now, template_id)
        )
    
    # LLM provider management
    def list_providers(self) -> List[sqlite3.Row]:
        """Get all LLM providers ordered by active status."""
        return self._execute(
            "SELECT * FROM llm_providers ORDER BY is_active DESC, name ASC"
        ).fetchall()
    
    def upsert_provider(self, name: str, provider_type: str, endpoint: str, 
                       api_key: str, model: str, settings: str = "", is_active: int = 1) -> None:
        """Insert or update LLM provider configuration."""
        existing = self._execute("SELECT id FROM llm_providers WHERE name=?", (name,)).fetchone()
        
        if existing:
            self._execute(
                """UPDATE llm_providers SET type=?, endpoint=?, api_key=?, model=?, settings=?, is_active=?
                   WHERE name=?""",
                (provider_type, endpoint, api_key, model, settings, is_active, name)
            )
        else:
            self._execute(
                """INSERT INTO llm_providers (name, type, endpoint, api_key, model, settings, is_active)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (name, provider_type, endpoint, api_key, model, settings, is_active)
            )
    
    def save_llm_response(self, template_id: Optional[int], session_id: Optional[int], 
                         prompt: str, response: str, provider: str, model: str) -> None:
        """Save LLM response to database."""
        now = get_current_timestamp()
        self._execute(
            """INSERT INTO llm_responses (template_id, session_id, prompt, response, provider, model, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (template_id, session_id, prompt, response, provider, model, now)
        )
    
    def close(self) -> None:
        """Close database connection."""
        self.conn.close()