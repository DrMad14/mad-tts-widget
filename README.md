<p align="center">
  <img src="assets/icon.png" width="96" alt="Mad TTS Widget Icon" />
</p>

<h1 align="center">Mad TTS Widget</h1>

<p align="center">
  <a href="https://drmad14.github.io/mad-tts-widget/"><strong>Launch Website &amp; Tutorials</strong></a> ·
  <a href="https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip"><strong>Download Portable Windows ZIP (v1.2.0)</strong></a>
</p>

<p align="center">
  A free, open-source <strong>Google Antigravity text-to-speech (TTS) &amp; read-aloud widget</strong> for Windows 10/11—built specifically to give Antigravity a Gemini-style Listen bar via its native <code>Stop</code> hook, plus universal highlighted text and clipboard reading with 318+ unlimited Microsoft neural voices (and automatic 100% offline fallback).
</p>

<p align="center">
  <a href="https://drmad14.github.io/mad-tts-widget/#launch-video">
    <img src="docs/assets/launch-poster.jpg" width="760" alt="Watch the Mad TTS Widget 60fps Launch Film" />
  </a>
</p>

<p align="center">
  <img src="assets/pill.png" alt="Floating Pill" />&nbsp;&nbsp;&nbsp;
  <img src="assets/docked.png" alt="Taskbar-Docked Bar" />
</p>

---

## Why Built Specifically for Google Antigravity?

Google Antigravity does not include a built-in **Listen / Read Aloud** button in its chat UI. **Mad TTS Widget** fills that gap natively on Windows 10/11 without API keys or daily rate limits:

| Option | Antigravity Integration | Cost &amp; Rate Limits | Speed &amp; Universal Use |
| :--- | :--- | :--- | :--- |
| **Mad TTS Widget** *(Built for Google Antigravity)* | Native `Stop` hook (`<150ms`), 10-reply history queue, Auto-Speak, Antigravity-aware media keys | **100% Free &amp; Unlimited** (318+ neural voices, no API key, offline fallback) | Starts in ~1s; also reads highlighted text &amp; clipboard |
| **Gemini API TTS** (`gemini-api tts`) | Extra agent turn or manual script; no persistent widget UI | Strict free-tier caps (~3 RPM, ~10–15 req/day) | 2–15s generation wait; not a general Windows reader |
| **Generic Clipboard Readers** | No native Antigravity `Stop` hook or reply queue | Free / open source | Must manually copy every single reply |

---

## Quick Install (Windows 10 / 11)

### Option 0: 1-Prompt Auto-Install (Google Antigravity)
Paste this into **Google Antigravity** (or point it to [`antigravity-setup.md`](https://drmad14.github.io/mad-tts-widget/assets/antigravity-setup.md)) and it will download, extract, connect the hook, add Start Menu Search, and launch the widget for you:

```text
Install and connect Mad TTS Widget on my Windows PC automatically using https://drmad14.github.io/mad-tts-widget/assets/antigravity-setup.md:
1. Download https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip and extract it to %LOCALAPPDATA%\MadTTSWidget (making sure MadTTSWidget.exe is in that folder).
2. Safely merge the "mad-tts-stop" Stop hook into %USERPROFILE%\.gemini\config\hooks.json pointing to "<INSTALL_DIR>\MadTTSWidget.exe" --stop-hook without overwriting existing hooks.
3. Create a Windows Start Menu shortcut for "Mad TTS Widget" pointing to MadTTSWidget.exe.
4. Launch MadTTSWidget.exe in the background and verify http://127.0.0.1:18765/new-reply and hooks.json are working.
```

### Option 1: Portable Download (No Python Needed)
1. Go to the [**Latest Release**](https://github.com/DrMad14/mad-tts-widget/releases/latest) and download **`MadTTSWidget-Windows.zip`**.
2. Extract the folder anywhere (e.g., `C:\Apps\MadTTSWidget\`).
3. *(Optional, for Antigravity users + Start Menu Search)* Double-click **`Connect-Antigravity-Hook.bat`** to wire the `Stop` hook and add **Mad TTS Widget** to your Windows Start Menu & Windows Search.
4. Double-click **`MadTTSWidget.exe`** to launch silently.

> **Windows SmartScreen Note:** Because this is a free, unsigned open-source app, Windows Defender SmartScreen may show *"Windows protected your PC"* on the first launch. Click **More info → Run anyway**.

### Option 2: Run from Source (Developers)
1. Make sure **Python 3.10+** is installed and on `PATH`.
2. Clone or download this repository, then double-click **`setup.bat`**.
   - Creates an isolated `.venv` and installs dependencies (`PySide6`, `edge-tts`, `pyttsx3`, `pynput`).
   - Generates `mad_tts.ico` and compiles `MadTTSWidget.exe` using Windows' built-in `.NET` compiler.
   - Adds **Mad TTS Widget** to your Windows Start Menu & Windows Search.
   - Safely merges the `mad-tts-stop` hook into `%USERPROFILE%\.gemini\config\hooks.json`.
3. Double-click **`MadTTSWidget.exe`** (or `launch.vbs`) to launch silently.

### Using with Claude Code or ChatGPT Codex (DIY Adapter)
Mad TTS Widget was built for Windows 10/11 + Google Antigravity, not Claude Code or Codex—but it's 100% open source (GNU GPLv3) with a simple local HTTP endpoint (`POST http://127.0.0.1:18765/new-reply`) and `data/history.json`. Hand [**`CLAUDE-CODEX-SETUP.md`**](CLAUDE-CODEX-SETUP.md) (or copy the 1-click prompt from the [**Tutorials page**](https://drmad14.github.io/mad-tts-widget/#claude-codex-tutorial)) to Claude Code or OpenAI Codex and let the agent download/fork the widget and wire its own completion hook automatically.

---

## Features

- **Two Compact Modes (Switch Anytime):**
  - **Floating Pill (`~152×42px`):** Play/Pause (double-click = Play Latest fresh), Stop, Clipboard. Drag anywhere and lock position per-monitor.
  - **Taskbar-Docked Bar (`36px` tall):** Sits on top of your Windows 11 taskbar (mirrored across all monitors or single monitor) with **Play/Pause**, **Stop**, **Clipboard**, **Live Speed (`1.0x`–`2.0x`)**, and **Fly-up Last 3 Replies (`^`)**.
- **Antigravity `Stop` Hook & Queued Auto-Speak:** Automatically captures and cleans assistant replies (strips code blocks, markdown, and raw URLs) in `<150ms`. When **Auto-Speak** is ON, back-to-back replies queue cleanly and play in order without cutting off what you're listening to.
- **Mixed-Language / Multilingual TTS (Bangla + English & More):** Automatically splits mixed-language text into per-script segments (including Bangla **dari `।`**) so every language in the same selection is read fluently by its own matching neural voice (e.g., English `en-US-AndrewNeural` + Bangla `bn-BD-PradeepNeural` / `bn-BD-NabanitaNeural`). Also supports Hindi, Arabic, Japanese, Korean, Chinese, and Cyrillic, plus a **Load All 300+** browser for **318+** Microsoft neural voices.
- **Instant Live Speed, Volume & Output Device:** Change speed (`1.0x`–`2.0x`), volume (`0–100%`), or output device **mid-sentence**. Automatically switches when you connect Bluetooth headphones or change your Windows default audio device.
- **Interactive Bottom Scrub Bar:** 2px progress line along the bottom edge; hover to expand to 5px and click/drag to seek anywhere.
- **Save Audio as MP3:** Right-click the widget or system tray icon → **Save Audio as MP3…** to export clean neural audio (including mixed-language audio).
- **Windows-Native Polish:** Separate **Hover** and **Idle Opacity** sliders, fullscreen auto-hide, single-instance protection, native **Task Manager → Startup apps** integration, **Reset Position**, **Open Log**, and **Check Updates**.

---

## Hardware Keyboard Media Keys (Context-Aware)

If your keyboard has dedicated media control keys (**Play/Pause**, **Stop**, **Next**, **Prev**), Mad TTS Widget automatically hooks into them **only when Mad TTS is playing/paused OR Antigravity is the active foreground window**. When Antigravity is closed/in the background and Mad TTS is idle, your media keys control Spotify, YouTube, or other media players normally. *(Can be toggled OFF anytime in **Settings → Widget**.)*

| Media Key | Tap Action | Press & Hold / Double-Press |
| :--- | :--- | :--- |
| **Play / Pause** | Play Latest (if idle) or Pause / Resume | **Double-press:** Read currently highlighted text (restoring your clipboard), or restart Latest if nothing is selected |
| **Stop** | Stop playback immediately | — |
| **Next** | Skip forward 1 sentence | **Press & hold (~0.45s):** Switch to the next (newer) Antigravity reply |
| **Prev** | Skip back 1 sentence | **Press & hold (~0.45s):** Switch to the previous (older) Antigravity reply |

*(Tip: You can also scroll your **mouse wheel** up/down over the widget to skip forward/back 1 sentence.)*

---

## Settings & Screenshots

<p align="center">
  <img src="assets/settings_audio.png" width="32%" alt="Audio Settings Tab" />
  <img src="assets/settings_widget.png" width="32%" alt="Widget Settings Tab" />
  <img src="assets/settings_hotkeys.png" width="32%" alt="Hotkeys Settings Tab" />
</p>

### All 10 Rebindable Global Hotkeys (**Settings → Hotkeys**)

Click any shortcut button in **Settings → Hotkeys** and press **any single key** (e.g., `F9`, `Pause`, `` ` ``) **or any key combination** (`Ctrl`, `Alt`, `Shift`, `Win` + key) to bind it live:

| Action | Default | Description |
| :--- | :--- | :--- |
| **Play Latest Reply** | `Ctrl+Shift+L` | Speak the most recent Antigravity reply |
| **Play / Pause Toggle** | *Not set* | Toggle play/pause (or play Latest if idle) |
| **Play Clipboard** | `Ctrl+Shift+C` | Clean & read Windows clipboard text |
| **Read Highlighted Text** | *Not set* | Copy & read highlighted text without losing your clipboard |
| **Stop Playback** | `Ctrl+Shift+X` | Stop playback and clear reply queue |
| **Skip Forward 1 Sentence** | *Not set* | Jump ahead one sentence |
| **Skip Back 1 Sentence** | *Not set* | Replay the previous sentence |
| **Previous (Older) Reply** | *Not set* | Step back to an older Antigravity reply |
| **Next (Newer) Reply** | *Not set* | Step forward to a newer Antigravity reply |
| **Toggle Auto-Speak Replies** | *Not set* | Turn Auto-Speak ON/OFF with a toast notification |

### Additional Settings Tabs & Smart Safeguards
- **Audio → Your Curated Language Voices & Custom Preview:** Type any text in any language into the **Preview** box to audition a voice live, and assign custom per-script voice overrides (e.g., English → Andrew, Bangla → Pradeep/Nabanita, Hindi → Swara) filtered under **My Curated Voices**.
- **Widget → Queue Replies & Mic Auto-Pause:** Choose whether new replies interrupt or queue behind active/paused playback (**Queue new replies instead of interrupting**), and automatically pause playback & defer auto-speak whenever your Windows microphone is active (**Auto-pause while microphone is active**).
- **Agents Tab:** One-click **Connect to Antigravity**, **Test Speech**, **Copy Setup Prompt** / **Save .md Blueprint…** for Claude Code, Codex, or OpenCode, and quick access to the Quickstart guide.
- **Advanced Tab & Crash Reporter:** Configure code-block/URL/Markdown stripping, trigger phrases, reply history limit, chunk sizing/timeouts/retries, local HTTP port, debug logging, and **Reset All Settings to Defaults**. Unhandled errors write to `crash.log` and offer a recovery dialog with **Restart App** and a username-sanitized **Report Issue on GitHub** link.

---

## Known Limitations

> [!NOTE]
> **Taskbar-Docked Mode on Secondary Monitors:** Taskbar-Docked mode works reliably most of the time, though Windows 11's taskbar Z-order can still be slightly quirky on secondary monitors. If clicking on a secondary monitor's taskbar causes the docked bar there to disappear, simply click anywhere on the widget on your **primary monitor** and it will reappear across all screens.

> **Note:** Built for personal Windows 10/11 + Antigravity workflows and shared as-is. Feel free to fork and customize!

---

## License & Commercial Use

Licensed under the **GNU General Public License v3.0 (GPLv3)** — see [LICENSE](LICENSE).

- **Open Source (Free):** Anyone may use, study, fork, and modify this project, provided any distributed forks or reskins remain open source under **GPLv3** with full source code available.
- **Commercial Licensing:** Interested in rebranding, bundling, or distributing a **closed-source / commercial** version? Contact the repository author for a commercial license.
