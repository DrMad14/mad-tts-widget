"""Fast (<50ms) Antigravity Stop lifecycle hook for agy-tts-widget.

Reads Stop hook JSON from stdin, extracts the latest assistant text from
transcriptPath, cleans it for speech according to config.json, updates
data/latest_reply.txt and data/history.json, optionally signals the widget
on configured trigger phrases, and always outputs {} on stdout.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from text_cleaner import clean_for_speech, make_preview

BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
DATA_DIR = BASE_DIR / "data"
LATEST_FILE = DATA_DIR / "latest_reply.txt"
HISTORY_FILE = DATA_DIR / "history.json"
CONFIG_FILE = BASE_DIR / "config.json"

DEFAULT_MAX_HISTORY = 10
DEFAULT_TRIGGER_PHRASES = ("read this aloud", "/speak")


def _extract_latest_reply(transcript_path: Path) -> str:
    """Scan transcript.jsonl from bottom for the latest assistant reply text."""
    if not transcript_path.exists():
        return ""

    size = transcript_path.stat().st_size
    read_bytes = min(size, 512 * 1024)
    with transcript_path.open("rb") as f:
        if size > read_bytes:
            f.seek(size - read_bytes)
        raw = f.read().decode("utf-8", errors="replace")

    lines = raw.splitlines()
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue

        if obj.get("type") == "PLANNER_RESPONSE":
            content = obj.get("content")
            if isinstance(content, str) and content.strip():
                return content

        if obj.get("role") == "assistant":
            content = obj.get("content")
            if isinstance(content, str) and content.strip():
                return content

    return ""


def _load_cfg() -> dict[str, Any]:
    try:
        if CONFIG_FILE.exists():
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                return cfg
    except Exception:
        pass
    return {}


def _update_history(cleaned_text: str, conversation_id: str, max_history: int) -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_FILE.write_text(cleaned_text, encoding="utf-8")

    history: list[dict] = []
    if HISTORY_FILE.exists():
        try:
            loaded = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []

    if history and history[0].get("text") == cleaned_text:
        return False

    now = datetime.now(timezone.utc).astimezone()
    entry = {
        "id": now.strftime("%Y%m%d%H%M%S%f"),
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "conversationId": conversation_id,
        "preview": make_preview(cleaned_text, 40),
        "text": cleaned_text,
    }
    history.insert(0, entry)
    history = history[: max(1, min(50, max_history))]
    HISTORY_FILE.write_text(
        json.dumps(history, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return True


def _notify_widget(port: int, text: str, force: bool) -> None:
    body = json.dumps({"text": text, "force": force}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/new-reply",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=0.25):
        pass


def main() -> None:
    try:
        raw_stdin = sys.stdin.read() if sys.stdin is not None else ""
        payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
    except Exception:
        payload = {}

    try:
        cfg = _load_cfg()
        port = int(cfg.get("local_port", 18765))
        max_history = int(cfg.get("max_history", DEFAULT_MAX_HISTORY))
        omit_code = bool(cfg.get("omit_code_blocks", True))
        strip_urls = bool(cfg.get("strip_urls", True))
        strip_md = bool(cfg.get("strip_markdown", True))
        raw_phrases = cfg.get("trigger_phrases", list(DEFAULT_TRIGGER_PHRASES))
        phrases = (
            [str(p).strip().lower() for p in raw_phrases if str(p).strip()]
            if isinstance(raw_phrases, list)
            else list(DEFAULT_TRIGGER_PHRASES)
        )

        transcript_str = payload.get("transcriptPath", "")
        conversation_id = str(payload.get("conversationId", ""))
        last_user_input = str(payload.get("lastUserInput", ""))

        if transcript_str:
            raw_reply = _extract_latest_reply(Path(transcript_str))
            cleaned = clean_for_speech(
                raw_reply,
                omit_code_blocks=omit_code,
                strip_urls=strip_urls,
                strip_markdown=strip_md,
            )
            if cleaned:
                is_new = _update_history(cleaned, conversation_id, max_history)
                lowered = last_user_input.lower()
                force = any(phrase in lowered for phrase in phrases)
                if is_new or force:
                    try:
                        _notify_widget(port, cleaned, force)
                    except Exception:
                        pass
    except Exception:
        pass

    try:
        if sys.stdout is not None:
            sys.stdout.write("{}\n")
            sys.stdout.flush()
    except Exception:
        pass


if __name__ == "__main__":
    main()
