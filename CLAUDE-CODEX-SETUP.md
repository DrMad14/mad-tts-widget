# Mad TTS Widget — Adapter Blueprint for Claude Code & OpenAI Codex (ChatGPT Codex)

> **Note:** Mad TTS Widget was originally built for **Windows 10/11 + Google Antigravity** (GNU GPLv3). Because it is 100% open source and exposes a clean local HTTP + file-history contract, **Claude Code** and **OpenAI Codex** can download or fork it and wire their own completion hooks in a couple of minutes.

- **Repository (Source):** `https://github.com/DrMad14/mad-tts-widget`
- **Portable Windows Build (No Python needed for the widget itself):** `https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip`
- **Reference Hook Implementation:** [`stop_hook.py`](https://github.com/DrMad14/mad-tts-widget/blob/main/stop_hook.py)
- **Speech Cleaner:** [`text_cleaner.py`](https://github.com/DrMad14/mad-tts-widget/blob/main/text_cleaner.py)

---

## How Mad TTS Widget Receives Replies (Ground-Truth Contract)

Whether you run the portable `.exe` or run from source, the widget listens on localhost and reads two files in its `data/` directory:

1. **Local HTTP Endpoint:**
   - **URL:** `POST http://127.0.0.1:18765/new-reply` *(port comes from `local_port` in `config.json`, default `18765`)*
   - **Body (JSON, UTF-8):**
     ```json
     {
       "text": "Cleaned plain-text reply ready for speech.",
       "force": false
     }
     ```
   - Set `"force": true` if the user explicitly asked to speak (e.g., `"read this aloud"` or `"/speak"`), or `"force": false` to respect the user's **Auto-Speak New Replies** toggle while still updating **Play Latest**.

2. **History & Latest Reply Files (inside `<INSTALL_DIR>/data/`):**
   - `data/latest_reply.txt` — plain UTF-8 text of the newest cleaned reply.
   - `data/history.json` — JSON array (rolling max `10` entries, newest at index `0`) so the widget's **Fly-up Last 3 Replies (`^`)** and **Next / Prev Reply** hotkeys work:
     ```json
     [
       {
         "id": "20261204014500123456",
         "timestamp": "2026-12-04 01:45:00",
         "conversationId": "session-or-thread-id",
         "preview": "First 40 chars of cleaned reply...",
         "text": "Cleaned plain-text reply ready for speech."
       }
     ]
     ```

3. **Speech Cleaning:**
   - Strip fenced code blocks, inline code backticks, markdown links/headings/bullets, and raw URLs before sending `text` (see `text_cleaner.py` -> `clean_for_speech()` and `make_preview()`).

---

## Option A — Instructions for Claude Code (Windows)

**Goal for Claude Code:** Download/install Mad TTS Widget, add a lightweight `Stop` hook bridge for Claude Code, and wire it into `~/.claude/settings.json`.

1. **Install the Widget:**
   - Either download and extract `MadTTSWidget-Windows.zip` into `%LOCALAPPDATA%\MadTTSWidget` (or `C:\Apps\MadTTSWidget`), **or** clone `https://github.com/DrMad14/mad-tts-widget.git` and run `setup.bat` if you want to customize/fork the Python source.
   - Create a Start Menu shortcut for `MadTTSWidget.exe` and launch it.

2. **Create a Claude Code `Stop` Hook Bridge (`<INSTALL_DIR>/claude_stop_hook.py`):**
   - Claude Code's `Stop` hook receives JSON on `stdin` with fields such as `session_id`, `transcript_path`, and `last_assistant_message` (and `stop_hook_active`).
   - Write a small Python script `<INSTALL_DIR>/claude_stop_hook.py` that:
     1. Reads `stdin` JSON safely (exits cleanly with `{}` on any error so it never blocks Claude Code).
     2. Extracts `last_assistant_message` directly if present, or falls back to reading the tail of `transcript_path` (`.jsonl`) for the latest assistant text message.
     3. Cleans markdown/code/URLs (either importing `clean_for_speech` from `text_cleaner.py` if running from source, or a clean regex helper).
     4. Updates `<INSTALL_DIR>/data/latest_reply.txt` and `<INSTALL_DIR>/data/history.json` (rolling last 10).
     5. Sends `POST http://127.0.0.1:18765/new-reply` with `{"text": cleaned, "force": false}` (timeout `0.25s`).
     6. Prints `{}` to `stdout`.

3. **Register the Hook in `%USERPROFILE%\.claude\settings.json`:**
   - Safely merge (preserving all existing settings and hooks):
     ```json
     {
       "hooks": {
         "Stop": [
           {
             "hooks": [
               {
                 "type": "command",
                 "command": "python \"C:\\Users\\<USER>\\AppData\\Local\\MadTTSWidget\\claude_stop_hook.py\"",
                 "timeout": 5
               }
             ]
           }
         ]
       }
     }
     ```
   - *(Tip: if you cloned the repo, point `python` to `<REPO>\.venv\Scripts\python.exe` so `text_cleaner.py` works with zero extra setup.)*

4. **Verify:**
   - Ensure `MadTTSWidget.exe` is running, test `claude_stop_hook.py` with sample `stdin` JSON, and confirm `data/latest_reply.txt`, `data/history.json`, and `http://127.0.0.1:18765/new-reply` all update cleanly.

---

## Option B — Instructions for OpenAI Codex / ChatGPT Codex CLI (Windows)

**Goal for Codex:** Download/install Mad TTS Widget, create a `notify` bridge script for Codex's `agent-turn-complete` event, and wire it into `%USERPROFILE%\.codex\config.toml`.

1. **Install the Widget:**
   - Download and extract `MadTTSWidget-Windows.zip` to `%LOCALAPPDATA%\MadTTSWidget` (or clone `https://github.com/DrMad14/mad-tts-widget.git` and run `setup.bat`), then launch `MadTTSWidget.exe`.

2. **Create a Codex `notify` Bridge (`<INSTALL_DIR>/codex_notify_hook.py`):**
   - Codex CLI invokes `notify` scripts with a JSON payload argument (`sys.argv[1]`) containing `"type": "agent-turn-complete"`, `"thread-id"`, and `"last-assistant-message"`.
   - Write `<INSTALL_DIR>/codex_notify_hook.py` to:
     1. Parse `sys.argv[1]` as JSON (falling back to `stdin` if needed).
     2. Check `payload.get("type") == "agent-turn-complete"` and extract `payload.get("last-assistant-message", "")`.
     3. Clean markdown/code blocks/URLs for speech.
     4. Update `<INSTALL_DIR>/data/latest_reply.txt` and `<INSTALL_DIR>/data/history.json` (rolling last 10, using `payload.get("thread-id", "")` as `conversationId`).
     5. `POST http://127.0.0.1:18765/new-reply` with `{"text": cleaned, "force": false}` (timeout `0.25s`), failing silently if the widget isn't running.

3. **Register `notify` in `%USERPROFILE%\.codex\config.toml`:**
   - Add or merge the `notify` array at the top level of `%USERPROFILE%\.codex\config.toml`:
     ```toml
     notify = ["python", "C:\\Users\\<USER>\\AppData\\Local\\MadTTSWidget\\codex_notify_hook.py"]
     ```

4. **Verify:**
   - Ensure `MadTTSWidget.exe` is running, run a quick dry-run of `codex_notify_hook.py` with a sample `agent-turn-complete` JSON payload, and confirm the widget speaks (when **Auto-Speak** is ON) or queues **Play Latest**.
