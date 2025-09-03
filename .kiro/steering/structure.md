# ClipMind Project Structure

## Root Directory Layout
```
clipmind/                 # Main package directory
├── services/            # Background services (hotkeys, tray, LLM, clipboard)
├── ui/                  # User interface components (Tkinter windows)
├── app.py              # Main application entry point and orchestration
├── config.py           # Configuration constants and paths
├── db.py               # Database layer (SQLite operations)
├── utils.py            # Utility functions and helpers
└── __init__.py         # Package initialization

clipmind.py             # Legacy entry point (imports from package)
run_clipmind.py         # Direct execution script
pyproject.toml          # Package configuration and dependencies
README.md               # Project documentation
```

## Package Organization Principles

### Services Layer (`clipmind/services/`)
- **Purpose**: Encapsulate background functionality and external integrations
- **Pattern**: Each service is self-contained with graceful degradation
- **Examples**: `hotkeys.py`, `tray.py`, `llm.py`, `clipboard.py`
- **Dependencies**: Services check for optional dependencies and disable features if unavailable

### UI Layer (`clipmind/ui/`)
- **Purpose**: Tkinter-based user interface components
- **Pattern**: Window classes with callback-based communication
- **Examples**: `dock.py` (main window), `review.py`, `settings.py`, `templates.py`
- **Threading**: UI updates use queue-based thread-safe pattern

### Core Modules
- **`app.py`**: Main application class, service orchestration, callback routing
- **`db.py`**: Database operations with connection management and schema
- **`config.py`**: Constants, paths, and configuration values
- **`utils.py`**: Shared utility functions and system integration

## File Naming Conventions
- **Services**: Descriptive nouns (`hotkeys.py`, `tray.py`, `llm.py`)
- **UI Components**: Window purpose (`dock.py`, `review.py`, `settings.py`)
- **Core Modules**: Functional purpose (`app.py`, `db.py`, `config.py`)

## Import Patterns
- **Relative Imports**: Use relative imports within package (`from .config import`)
- **Service Dependencies**: Optional imports with graceful fallback
- **Type Hints**: Full typing support with `from typing import`

## Data Flow Architecture
1. **Services** → **App** (callbacks and events)
2. **App** → **Database** (data persistence)
3. **App** → **UI** (state updates via callbacks)
4. **UI** → **App** (user actions via callbacks)

## Configuration Management
- **Constants**: Defined in `config.py` with type hints
- **User Settings**: Stored in SQLite database via `db.py`
- **Paths**: Centralized path generation functions in `config.py`
- **State**: Application state managed in main `ClipMindApp` class