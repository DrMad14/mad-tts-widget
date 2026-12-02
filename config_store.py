"""Configuration store and curated voice catalog for agy-tts-widget."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
CONFIG_FILE = BASE_DIR / "config.json"
DATA_DIR = BASE_DIR / "data"
LATEST_FILE = DATA_DIR / "latest_reply.txt"
HISTORY_FILE = DATA_DIR / "history.json"

APP_VERSION = "1.2.0"
GITHUB_REPO = "DrMad14/mad-tts-widget"

SPEED_OPTIONS = [1.0, 1.25, 1.5, 1.75, 2.0]

VOICE_CATALOG = [
    ("en-US-AndrewNeural", "Andrew — Warm, natural male (US)"),
    ("en-US-AriaNeural", "Aria — Clear, natural female (US)"),
    ("en-US-AvaNeural", "Ava — Expressive, conversational female (US)"),
    ("en-US-BrianNeural", "Brian — Calm, deep male (US)"),
    ("en-US-EmmaNeural", "Emma — Friendly, articulate female (US)"),
    ("en-GB-SoniaNeural", "Sonia — Crisp British female (UK)"),
    ("en-GB-RyanNeural", "Ryan — Clear British male (UK)"),
    ("bn-BD-PradeepNeural", "Pradeep — Natural male (Bangla BD)"),
    ("bn-BD-NabanitaNeural", "Nabanita — Natural female (Bangla BD)"),
]

DEFAULT_CONFIG: dict[str, Any] = {
    "engine": "edge-tts",
    "voice": "en-US-AndrewNeural",
    "audio_device": "default",
    "speed": 1.25,
    "window_x": None,
    "window_y": None,
    "monitor_name": None,
    "position_locked": False,
    "hover_opacity": 95,
    "idle_opacity": 18,
    "auto_speak": False,
    "auto_detect_language": True,
    "docked_mode": False,
    "dock_all_monitors": True,
    "dock_offset_x": None,
    "fullscreen_hide": True,
    "volume": 100,
    "media_keys_enabled": True,
    "local_port": 18765,
    "hotkeys": {
        "play_latest": "<ctrl>+<shift>+l",
        "play_pause": "",
        "play_clipboard": "<ctrl>+<shift>+c",
        "play_selection": "",
        "stop": "<ctrl>+<shift>+x",
        "skip_next": "",
        "skip_prev": "",
        "reply_prev": "",
        "reply_next": "",
        "toggle_auto_speak": "",
    },
}


def load_config() -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    if k == "hotkeys" and isinstance(v, dict):
                        cfg["hotkeys"].update(v)
                    else:
                        cfg[k] = v
        except Exception:
            pass
    if cfg.get("speed") not in SPEED_OPTIONS:
        cfg["speed"] = 1.25
    if cfg.get("engine") not in ("edge-tts", "windows-offline"):
        cfg["engine"] = "edge-tts"
    try:
        cfg["hover_opacity"] = max(30, min(100, int(cfg.get("hover_opacity", 95))))
    except Exception:
        cfg["hover_opacity"] = 95
    try:
        cfg["idle_opacity"] = max(5, min(100, int(cfg.get("idle_opacity", 18))))
    except Exception:
        cfg["idle_opacity"] = 18
    try:
        cfg["volume"] = max(0, min(100, int(cfg.get("volume", 100))))
    except Exception:
        cfg["volume"] = 100
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    try:
        CONFIG_FILE.write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def load_history() -> list[dict[str, Any]]:
    if not HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []
