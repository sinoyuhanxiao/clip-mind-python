# ClipMind Product Overview

ClipMind is a Windows desktop application for capturing and managing clipboard history with AI-powered processing capabilities.

## Core Features
- **Global Hotkeys**: `Ctrl+Alt+A` (toggle capture), `Ctrl+Win+C` (capture clipboard)
- **Session Management**: Organize captures into sessions with SQLite persistence
- **System Tray Integration**: Background operation with quick access menu
- **LLM Processing**: Support for OpenAI, Anthropic, and Ollama providers
- **Template System**: Reusable prompts for AI processing
- **Export Options**: TXT, JSON, and Markdown formats

## Target Platform
- Windows-specific (requires global hotkeys and system tray)
- Python 3.8+ required
- Administrator privileges recommended for elevated app hotkey support

## User Workflow
1. Start capture session via hotkey or UI
2. Copy text normally - automatically captured when session active
3. Stop session to review captured items
4. Process items with AI templates or export data
5. Manage templates and LLM provider settings

## Key Value Propositions
- Seamless clipboard history capture during focused work sessions
- AI-powered text processing with customizable templates
- Persistent storage with session organization
- Background operation with minimal UI disruption