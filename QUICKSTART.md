# Mad TTS Widget — Quickstart

A sleek, always-on-top Windows TTS widget with **Floating Pill** and **Taskbar-Docked** modes for listening to Antigravity replies and clipboard text.

## How to Launch
- **Normal (silent, no console window):** Double-click `MadTTSWidget.exe` (or `launch.vbs`)
- **Debug mode (shows console if troubleshooting):** Double-click `launch_debug.bat`
- **Windows Startup (Task Manager → Startup apps):** Toggle **Launch silently when Windows starts** in Settings (or run `toggle_startup.bat`)

## Two Modes (Switch Anytime in Settings or Right-Click)
1. **Floating Pill (`~160×44px`):** Play/Pause (double-click = Play Latest fresh), Stop, Clipboard. Drag anywhere and lock position per-monitor in Settings.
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

## Global Hotkeys & Settings
- **`Ctrl+Shift+L`** — Play Latest Antigravity reply
- **`Ctrl+Shift+C`** — Play Windows Clipboard
- **`Ctrl+Shift+X`** — Stop playback
- **Volume & Speed:** Adjust Volume (`0–100%`) and Speed (`1.0x`–`2.0x`) live mid-sentence in Settings or the Tray menu.
- **Settings & Crash Log:** Edit `config.json` for custom hotkeys; check `app.log` if anything misbehaves.
