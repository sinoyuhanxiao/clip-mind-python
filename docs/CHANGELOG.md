# ClipMind Changelog

## [2025-09-02] - CRUD Operations and Text Preview
### Added
- **Full CRUD Operations**: Create, read, update, and delete individual captured items
- **Text Preview Window**: View all captured items in a single scrollable text area with copy functionality
- **Clear All Functionality**: Clear entire sessions from both dock and review windows
- **Item Management UI**: Edit dialog with content and source app fields, double-click to edit items
- **Database Methods**: `update_item()`, `delete_item()`, `clear_session_items()` for comprehensive item management

### Changed
- **Review Window**: Enhanced with Edit/Delete/Clear All buttons and improved item tree with ID column
- **Dock Window**: Added "Clear All Items" button for quick session clearing
- **Database Schema**: Extended with item management operations while maintaining backward compatibility

### Technical Details
- Thread-safe operations with proper UI queue handling and item list synchronization
- Confirmation dialogs for all destructive operations (delete, clear)
- Real-time UI updates after CRUD operations with session count maintenance
- New `TextPreviewWindow` class for formatted item display and clipboard integration

## [2025-08-31] - Auto-Session Management
### Added
- Automatic session creation when using `Ctrl+Win+C` hotkey while not currently capturing
- Enhanced logging for clipboard read operations after auto-copy attempts

### Changed
- `Ctrl+Win+C` hotkey now intelligently starts a new capture session if none is active
- Improved user workflow - no need to manually start session before using auto-capture hotkey

### Technical Details
- Modified `auto_capture()` method to check capture state and auto-start sessions
- Maintains all existing functionality while adding intelligent session management
- Added warning logs when clipboard is empty after auto-copy attempts

## [2025-08-31] - Enhanced Auto-Capture
### Added
- Auto-copy functionality to `Ctrl+Win+C` hotkey - now automatically copies selected text before capturing
- Graceful fallback handling when keyboard library is unavailable
- 0.1 second delay to ensure clipboard updates before reading

### Changed
- Enhanced `auto_capture()` method in `clipmind/app.py` to perform `Ctrl+C` before clipboard read
- Improved user workflow - highlight text and press `Ctrl+Win+C` to capture directly

### Technical Details
- Uses keyboard library's `send()` method to simulate `Ctrl+C` keypress
- Maintains backward compatibility with existing clipboard-only capture behavior
- Added comprehensive error handling and logging for copy operation failures