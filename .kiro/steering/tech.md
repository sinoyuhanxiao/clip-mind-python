# ClipMind Technical Stack

## Build System & Package Management
- **Build System**: setuptools with pyproject.toml configuration
- **Package Manager**: pip (standard Python package installation)
- **Virtual Environment**: `.venv` directory for isolated dependencies

## Core Dependencies
- **keyboard**: Global hotkey registration and handling
- **pyperclip**: Cross-platform clipboard access
- **pystray**: System tray icon and menu functionality
- **pillow**: Image processing for tray icon generation
- **requests**: HTTP client for LLM API calls
- **psutil**: System process utilities

## Development Dependencies
- **pytest**: Testing framework
- **black**: Code formatting (line-length: 88, target: py38)
- **mypy**: Static type checking with strict configuration

## Database & Storage
- **SQLite**: Embedded database via Python's sqlite3 module
- **Storage Location**: `%APPDATA%\ClipMind\` directory
- **Database File**: `clipmind.db` with row factory for dict-like access

## Architecture Patterns
- **Service Layer**: Modular services (hotkeys, tray, LLM, clipboard)
- **Database Layer**: Centralized Database class with connection management
- **UI Layer**: Tkinter-based windows with callback pattern
- **Threading**: Daemon threads for background services
- **Queue-based UI Updates**: Thread-safe UI updates via queue.Queue

## Common Commands

### Development Setup
```bash
# Install in development mode
pip install -e .

# Install with dev dependencies
pip install -e .[dev]
```

### Code Quality
```bash
# Format code
black clipmind/

# Type checking
mypy clipmind/

# Run tests
pytest
```

### Running the Application
```bash
# Command line execution
python -m clipmind.app

# Or if installed as package
clipmind

# Direct script execution
python run_clipmind.py
```

## Platform Requirements
- **Windows**: Required for global hotkeys and system tray
- **Python**: 3.8+ with type hints support
- **Admin Rights**: Recommended for hotkeys in elevated applications