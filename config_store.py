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

APP_VERSION = "1.3.0"
GITHUB_REPO = "DrMad14/mad-tts-widget"

SPEED_OPTIONS = [1.0, 1.25, 1.5, 1.75, 2.0]

VOICE_CATALOG = [
    ("en-US-AndrewNeural", "Andrew — US Male (Natural)"),
    ("en-US-AvaNeural", "Ava — US Female (Natural)"),
    ("en-US-EmmaNeural", "Emma — US Female (Natural)"),
    ("en-US-BrianNeural", "Brian — US Male (Natural)"),
    ("en-GB-SoniaNeural", "Sonia — UK Female"),
    ("en-GB-RyanNeural", "Ryan — UK Male"),
    ("en-US-JennyNeural", "Jenny — US Female"),
    ("en-US-AriaNeural", "Aria — US Female"),
    ("en-US-GuyNeural", "Guy — US Male"),
    ("bn-BD-PradeepNeural", "Pradeep — Bangla Male"),
    ("bn-BD-NabanitaNeural", "Nabanita — Bangla Female"),
]

BUILT_IN_SCRIPT_VOICES: dict[str, list[tuple[str, str]]] = {
    "latin": [
        ("en-US-AndrewNeural", "Andrew — US Male (Natural)"),
        ("en-US-AvaNeural", "Ava — US Female (Natural)"),
        ("en-US-EmmaNeural", "Emma — US Female (Natural)"),
        ("en-US-BrianNeural", "Brian — US Male (Natural)"),
        ("en-GB-SoniaNeural", "Sonia — UK Female"),
        ("en-GB-RyanNeural", "Ryan — UK Male"),
        ("en-US-JennyNeural", "Jenny — US Female"),
        ("en-US-AriaNeural", "Aria — US Female"),
        ("en-US-GuyNeural", "Guy — US Male"),
    ],
    "bengali": [
        ("bn-BD-PradeepNeural", "Pradeep — Bangla BD Male"),
        ("bn-BD-NabanitaNeural", "Nabanita — Bangla BD Female"),
        ("bn-IN-BashkarNeural", "Bashkar — Bangla IN Male"),
        ("bn-IN-TanishaaNeural", "Tanishaa — Bangla IN Female"),
    ],
    "devanagari": [
        ("hi-IN-MadhurNeural", "Madhur — Hindi Male"),
        ("hi-IN-SwaraNeural", "Swara — Hindi Female"),
        ("mr-IN-ManoharNeural", "Manohar — Marathi Male"),
        ("mr-IN-AarohiNeural", "Aarohi — Marathi Female"),
    ],
    "arabic": [
        ("ar-SA-HamedNeural", "Hamed — Arabic Male"),
        ("ar-SA-ZariyahNeural", "Zariyah — Arabic Female"),
        ("ar-EG-ShakirNeural", "Shakir — Egyptian Arabic Male"),
        ("ar-EG-SalmaNeural", "Salma — Egyptian Arabic Female"),
    ],
    "japanese": [
        ("ja-JP-KeitaNeural", "Keita — Japanese Male"),
        ("ja-JP-NanamiNeural", "Nanami — Japanese Female"),
    ],
    "korean": [
        ("ko-KR-InJoonNeural", "InJoon — Korean Male"),
        ("ko-KR-SunHiNeural", "SunHi — Korean Female"),
    ],
    "cjk": [
        ("zh-CN-YunxiNeural", "Yunxi — Chinese Male"),
        ("zh-CN-XiaoxiaoNeural", "Xiaoxiao — Chinese Female"),
        ("zh-TW-YunJheNeural", "YunJhe — Taiwanese Male"),
        ("zh-TW-HsiaoChenNeural", "HsiaoChen — Taiwanese Female"),
    ],
    "cyrillic": [
        ("ru-RU-DmitryNeural", "Dmitry — Russian Male"),
        ("ru-RU-SvetlanaNeural", "Svetlana — Russian Female"),
    ],
}

SCRIPT_LABELS: list[tuple[str, str]] = [
    ("latin", "English / Latin"),
    ("bengali", "Bengali (Bangla)"),
    ("devanagari", "Hindi / Devanagari"),
    ("arabic", "Arabic"),
    ("japanese", "Japanese"),
    ("korean", "Korean"),
    ("cjk", "Chinese (CJK)"),
    ("cyrillic", "Cyrillic / Russian"),
]

DEFAULT_PREVIEW_TEXT = (
    "The quick brown fox jumps over the lazy dog. "
    "Here is how I sound reading your replies."
)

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
    "queue_replies": False,
    "pause_on_mic_active": True,
    "auto_detect_language": True,
    "language_voices": {},
    "preview_text": DEFAULT_PREVIEW_TEXT,
    "docked_mode": False,
    "dock_all_monitors": True,
    "dock_offset_x": None,
    "fullscreen_hide": True,
    "volume": 100,
    "media_keys_enabled": True,
    "local_port": 18765,
    "omit_code_blocks": True,
    "strip_urls": True,
    "strip_markdown": True,
    "max_history": 10,
    "trigger_phrases": ["read this aloud", "/speak"],
    "chunk_max_chars": 240,
    "chunk_timeout_sec": 8,
    "chunk_retries": 2,
    "debug_logging": False,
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


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        return max(lo, min(hi, int(val)))
    except Exception:
        return default


def load_config() -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    if k == "hotkeys" and isinstance(v, dict):
                        cfg["hotkeys"].update(v)
                    elif k == "language_voices" and isinstance(v, dict):
                        cfg["language_voices"].update(
                            {str(sk): str(sv) for sk, sv in v.items() if sv}
                        )
                    else:
                        cfg[k] = v
        except Exception:
            pass

    if cfg.get("speed") not in SPEED_OPTIONS:
        cfg["speed"] = 1.25
    if cfg.get("engine") not in ("edge-tts", "windows-offline"):
        cfg["engine"] = "edge-tts"
    migrated = False
    if cfg.get("voice") == "en-US-AndrewMultilingualNeural":
        cfg["voice"] = "en-US-AndrewNeural"
        migrated = True
    if not isinstance(cfg.get("language_voices"), dict):
        cfg["language_voices"] = {}
    else:
        for sk, sv in list(cfg["language_voices"].items()):
            if sv == "en-US-AndrewMultilingualNeural":
                cfg["language_voices"][sk] = "en-US-AndrewNeural"
                migrated = True
    if migrated and cfg.get("chunk_timeout_sec") == 15:
        cfg["chunk_timeout_sec"] = 8
    if not isinstance(cfg.get("trigger_phrases"), list):
        cfg["trigger_phrases"] = list(DEFAULT_CONFIG["trigger_phrases"])
    else:
        cfg["trigger_phrases"] = [
            str(p).strip() for p in cfg["trigger_phrases"] if str(p).strip()
        ]
    if not str(cfg.get("preview_text", "")).strip():
        cfg["preview_text"] = DEFAULT_PREVIEW_TEXT

    cfg["hover_opacity"] = _clamp_int(cfg.get("hover_opacity"), 30, 100, 95)
    cfg["idle_opacity"] = _clamp_int(cfg.get("idle_opacity"), 5, 100, 18)
    cfg["volume"] = _clamp_int(cfg.get("volume"), 0, 100, 100)
    cfg["local_port"] = _clamp_int(cfg.get("local_port"), 1024, 65535, 18765)
    cfg["max_history"] = _clamp_int(cfg.get("max_history"), 1, 50, 10)
    cfg["chunk_max_chars"] = _clamp_int(cfg.get("chunk_max_chars"), 80, 600, 240)
    cfg["chunk_timeout_sec"] = _clamp_int(cfg.get("chunk_timeout_sec"), 3, 60, 8)
    cfg["chunk_retries"] = _clamp_int(cfg.get("chunk_retries"), 0, 5, 2)
    if migrated and CONFIG_FILE.exists():
        save_config(cfg)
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
