<p align="center">
  <img src="assets/icon.png" width="96" alt="Mad TTS Widget Icon" />
</p>

<h1 align="center">Mad TTS Widget</h1>

<p align="center">
  A lightweight, free, dark-mode Windows 11 floating pill &amp; taskbar-docked TTS bar that reads your latest <strong>Antigravity</strong> replies, highlighted text, or Windows clipboard aloud using neural voices (with automatic 100% offline fallback).
</p>

<p align="center">
  <img src="assets/pill.png" alt="Floating Pill" />&nbsp;&nbsp;&nbsp;
  <img src="assets/docked.png" alt="Taskbar-Docked Bar" />
</p>

---

## Features

- **Two Compact Modes (Switch Anytime):**
  - **Floating Pill (`~152×42px`):** Play/Pause (double-click = Play Latest fresh), Stop, Clipboard. Drag anywhere and lock position per-monitor.
  - **Taskbar-Docked Bar (`36px` tall):** Sits on top of your Windows 11 taskbar (mirrored across all monitors or single monitor) with **Play/Pause**, **Stop**, **Clipboard**, **Live Speed (`1.0x`–`2.0x`)**, and **Fly-up Last 3 Replies (`^`)**.
- **Antigravity `Stop` Hook:** Automatically captures and cleans assistant replies (strips code blocks, markdown, and raw URLs) in `<150ms` and queues back-to-back replies cleanly when **Auto-Speak** is ON.
- **Free Neural Voices + Offline Fallback:** Streams sentence-by-sentence via `edge-tts` (including a **300+ voice library** across all languages, plus **Auto-detect language voice** that automatically switches to Bangla `bn-BD-PradeepNeural` / `bn-BD-NabanitaNeural`, Hindi, Arabic, Japanese, Korean, Chinese, or Cyrillic) and falls back to Windows SAPI5 (`pyttsx3`) if offline.
- **Instant Live Speed, Volume & Output Device:** Change speed (`1.0x`–`2.0x`), volume (`0–100%`), or output device (automatically tracks Bluetooth/Windows default switches) **mid-sentence** without restarting.
- **Interactive Bottom Scrub Bar:** 2px progress line along the bottom edge; hover to expand to 5px and click/drag to seek anywhere.
- **Context-Aware Keyboard Media Keys:** Active when Mad TTS is playing *or* Antigravity is in the foreground (otherwise media keys control Spotify/YouTube normally):
  - **Play/Pause:** Single-press plays Latest / pauses; **double-press** reads currently highlighted text aloud (preserving your clipboard) or falls back to Latest.
  - **Stop:** Stops playback immediately.
  - **Next / Prev:** Tap to skip ±1 sentence (also works via **mouse wheel**); **press & hold** to switch to the older/newer Antigravity reply.
- **Tabbed Settings (`Audio` | `Widget` | `Hotkeys`):** Click-to-record custom global hotkeys in-app, adjust both **Hover** and **Idle Opacity** sliders, reset window position, open `app.log`, or check GitHub for updates.
- **Save Audio as MP3 & Windows Polish:** Right-click the widget or tray icon → **Save Audio as MP3…**, single-instance protection, fullscreen auto-hide, silent `MadTTSWidget.exe` launcher, Start Menu search, and native **Task Manager → Startup apps** support.

<p align="center">
  <img src="assets/settings.png" width="420" alt="Settings Window" />
</p>

---

## Quick Install (Windows 10 / 11)

1. Make sure **Python 3.10+** is installed and on `PATH`.
2. Clone or download this repository, then double-click **`setup.bat`**.
   - Creates an isolated `.venv` and installs dependencies (`PySide6`, `edge-tts`, `pyttsx3`, `pynput`).
   - Generates `mad_tts.ico` and compiles `MadTTSWidget.exe` using Windows' built-in `.NET` compiler.
   - Adds **Mad TTS Widget** to your Windows Start Menu & Windows Search.
   - Safely merges the `mad-tts-stop` hook into `%USERPROFILE%\.gemini\config\hooks.json`.
3. Double-click **`MadTTSWidget.exe`** (or `launch.vbs`) to launch silently.

> **Note:** Built for personal Windows 11 + Antigravity workflows and shared as-is. Feel free to fork and customize!

> [!NOTE]
> **Known Limitation — Taskbar-Docked Mode on Secondary Monitors:** Taskbar-Docked mode works reliably most of the time, though Windows 11's taskbar Z-order can still be slightly quirky on secondary monitors. If clicking on a secondary monitor's taskbar causes the docked bar there to disappear, simply click anywhere on the widget on your **primary monitor** and it will reappear across all screens.

---

## Global Hotkeys

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+Shift+L` | Play Latest Antigravity reply |
| `Ctrl+Shift+C` | Clean & read Windows Clipboard |
| `Ctrl+Shift+X` | Stop playback |

Hotkeys and defaults can be customized anytime in `config.json` (created from `config.example.json` on first setup).

---

## License & Commercial Use

Licensed under the **GNU General Public License v3.0 (GPLv3)** — see [LICENSE](LICENSE).

- **Open Source (Free):** Anyone may use, study, fork, and modify this project, provided any distributed forks or reskins remain open source under **GPLv3** with full source code available.
- **Commercial Licensing:** Interested in rebranding, bundling, or distributing a **closed-source / commercial** version? Contact the repository author for a commercial license.
