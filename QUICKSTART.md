# Mad TTS Widget — Quickstart

A sleek, always-on-top Windows TTS widget with **Floating Pill** and **Taskbar-Docked** modes for listening to Antigravity replies and clipboard text.

## One-Prompt AI Auto-Install (Google Antigravity)
Paste this prompt into **Google Antigravity** (or hand it [`docs/assets/antigravity-setup.md`](https://drmad14.github.io/mad-tts-widget/assets/antigravity-setup.md)) to download, install, connect, and launch automatically:
```text
Install and connect Mad TTS Widget on my Windows PC automatically using https://drmad14.github.io/mad-tts-widget/assets/antigravity-setup.md:
1. Download https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip and extract it to %LOCALAPPDATA%\MadTTSWidget (making sure MadTTSWidget.exe is in that folder).
2. Safely merge the "mad-tts-stop" Stop hook into %USERPROFILE%\.gemini\config\hooks.json pointing to "<INSTALL_DIR>\MadTTSWidget.exe" --stop-hook without overwriting existing hooks.
3. Create a Windows Start Menu shortcut for "Mad TTS Widget" pointing to MadTTSWidget.exe.
4. Launch MadTTSWidget.exe in the background and verify http://127.0.0.1:18765/new-reply and hooks.json are working.
```

## Using with Claude Code or ChatGPT Codex (DIY Adapter)
Mad TTS Widget was built for Windows 10/11 + Google Antigravity, so Claude Code and Codex aren't wired out of the box—but it's open source (GNU GPLv3) and exposes `POST http://127.0.0.1:18765/new-reply` + `data/history.json`. Copy this prompt (or share [`CLAUDE-CODEX-SETUP.md`](CLAUDE-CODEX-SETUP.md)) into **Claude Code** or **OpenAI Codex CLI** so the agent downloads/forks and wires itself up:
```text
Download or fork Mad TTS Widget (https://github.com/DrMad14/mad-tts-widget) and adapt it to work with you on my Windows PC using the blueprint at https://drmad14.github.io/mad-tts-widget/assets/claude-codex-adapter.md:
1. Install Mad TTS Widget from https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip into %LOCALAPPDATA%\MadTTSWidget (or clone the repo and run setup.bat if modifying source).
2. Create a lightweight hook/notify bridge script that extracts your latest assistant reply, strips markdown/code/URLs, updates data/latest_reply.txt and data/history.json (rolling last 10), and POSTs {"text": cleaned, "force": false} to http://127.0.0.1:18765/new-reply.
3. Wire it into my active agent config (~/.claude/settings.json Stop hook for Claude Code, or ~/.codex/config.toml notify for OpenAI Codex) without overwriting existing settings.
4. Launch MadTTSWidget.exe and verify the hook end-to-end.
```

## How to Launch
- **Normal (silent, no console window):** Double-click `MadTTSWidget.exe` (or `launch.vbs`)
- **Debug mode (shows console if troubleshooting):** Double-click `launch_debug.bat`
- **Windows Startup (Task Manager → Startup apps):** Toggle **Launch silently when Windows starts** in Settings (or run `toggle_startup.bat`)

## Two Modes (Switch Anytime in Settings or Right-Click)
1. **Floating Pill (`~152×42px`):** Play/Pause (double-click = Play Latest fresh), Stop, Clipboard. Drag anywhere and lock position per-monitor in Settings.
2. **Taskbar-Docked Bar (`36px` tall):** Sits neatly on your Windows taskbar (mirrored across all monitors or single monitor) with **Play/Pause**, **Stop**, **Clipboard**, **Live Speed** (`1.0x`–`2.0x`), and **Fly-up Last 3 Replies (`^`)**. *(Tip: On secondary monitors, if clicking the taskbar hides the docked bar, click anywhere on the widget on your primary monitor to bring it back on all screens.)*

## Smart Controls
- **Interactive Bottom Progress Bar:** 2px line along the bottom edge; hover to expand to 5px and click/drag to scrub anywhere in the reply.
- **Sentence Skip ±1:** Scroll your mouse wheel over the widget (or use your keyboard's **Next / Prev** media keys while Mad TTS is speaking) to skip forward or replay the previous sentence.
- **Hardware Media Keys (Context-Aware):** Active when Mad TTS is playing **or** Antigravity is in the foreground (otherwise your media keys control Spotify/YouTube normally; toggleable in Settings):
  - **Play/Pause:** Single-press plays Latest (if idle) or pauses/resumes; **double-press** reads your currently highlighted text aloud (or restarts Latest if nothing is highlighted).
  - **Stop:** Stops playback immediately.
  - **Next / Prev:** Tap to skip forward/back 1 sentence; **press & hold** to switch to the older/newer Antigravity reply.
- **Save Audio as MP3:** Right-click the widget or system tray icon → **Save Audio as MP3…** to export the current/latest reply or clipboard as a clean `.mp3` file.
- **Auto-Speak New Replies:** Toggle in Settings, pill right-click, or tray. Queues back-to-back Antigravity replies cleanly without cutting off the current reply. A subtle blue ring around the status dot shows when Auto-Speak is ON.
- **Hover / Idle Transparency:** Fades to 18% when idle and rises to your chosen opacity on hover.
- **Fullscreen Auto-Hide:** Automatically hides during fullscreen videos or games.

## Global Hotkeys & Tabbed Settings (`Audio` | `Widget` | `Hotkeys` | `Agents` | `Advanced`)
- **Audio Tab:** Pick your TTS engine, voice, **live custom-text Preview** (type any text in any language), output device, speed, volume, and **Your Curated Language Voices** (assign a preferred neural voice per language script like English, Bangla, Hindi, Arabic, CJK, or browse **My Curated Voices** / **Load All 300+**).
- **Widget Tab:** Adjust **Hover / Idle Opacity**, **Dock to Taskbar**, **Queue new replies instead of interrupting** (OFF by default — interrupts immediately when a new reply arrives; turn ON to finish/hold the current reply first), **Auto-pause while microphone is active** (ON by default — pauses playback and defers auto-speak while dictating), context-aware **Media Keys**, and **Windows Startup**.
- **Hotkeys Tab:** Open **Settings → Hotkeys**, click any shortcut button, and press your custom key combo (no need to edit `config.json`). Defaults: `Ctrl+Shift+L` (Latest), `Ctrl+Shift+C` (Clipboard), `Ctrl+Shift+X` (Stop), plus an optional **Read Highlighted Text** shortcut.
- **Agents Tab:** One-click **Connect to Antigravity**, **Test Speech**, **Copy Setup Prompt**, **Save .md Blueprint…** (for Claude Code / Codex / OpenCode), and **Open Quickstart Guide**.
- **Advanced Tab:** Control speech cleaning (**Omit fenced code blocks**, **Strip raw URLs**, **Strip Markdown formatting**, **Trigger Phrases**), **Max Saved Replies**, **Chunk Max Chars / Timeout / Retries**, **Local HTTP Port**, **Verbose debug logging**, or **Reset All Settings to Defaults**.
- **Maintenance Footer:** Use **Reset Position**, **Open Log**, and **Check Updates** in the Settings footer. Automatic crash reports (`crash.log`) include a one-click **Restart App** and sanitized **Report Issue on GitHub** dialog.
