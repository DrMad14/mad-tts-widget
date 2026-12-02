"""Fast (<50ms) Antigravity Stop lifecycle hook for agy-tts-widget.

Reads Stop hook JSON from stdin, extracts the latest assistant text from
transcriptPath, cleans it for speech, updates data/latest_reply.txt and
data/history.json (rolling last 10), optionally signals the widget on
"read this aloud" / "/speak", and always outputs {} on stdout.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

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

MAX_HISTORY = 10
TRIGGER_PHRASES = ("read this aloud", "/speak")


def _extract_latest_reply(transcript_path: Path) -> str:
    """Scan transcript.jsonl from bottom for the latest assistant reply text."""
    if not transcript_path.exists():
        return ""

    # Read tail bytes (up to 512 KB) to stay fast on long conversations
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

        # Antigravity 2.0 transcript format: type == "PLANNER_RESPONSE" with "content"
        if obj.get("type") == "PLANNER_RESPONSE":
            content = obj.get("content")
            if isinstance(content, str) and content.strip():
                return content

        # Fallback for generic role-based transcripts
        if obj.get("role") == "assistant":
            content = obj.get("content")
            if isinstance(content, str) and content.strip():
                return content

    return ""


def _load_port() -> int:
    try:
        if CONFIG_FILE.exists():
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            return int(cfg.get("local_port", 18765))
    except Exception:
        pass
    return 18765


def _update_history(cleaned_text: str, conversation_id: str) -> bool:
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

    # Avoid duplicating identical consecutive reply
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
    history = history[:MAX_HISTORY]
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
        raw_stdin = sys.stdin.read()
        payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
    except Exception:
        payload = {}

    try:
        transcript_str = payload.get("transcriptPath", "")
        conversation_id = str(payload.get("conversationId", ""))
        last_user_input = str(payload.get("lastUserInput", ""))

        if transcript_str:
            raw_reply = _extract_latest_reply(Path(transcript_str))
            cleaned = clean_for_speech(raw_reply)
            if cleaned:
                is_new = _update_history(cleaned, conversation_id)
                lowered = last_user_input.lower()
                force = any(phrase in lowered for phrase in TRIGGER_PHRASES)
                if is_new or force:
                    try:
                        _notify_widget(_load_port(), cleaned, force)
                    except Exception:
                        pass
    except Exception:
        # Never block or break Antigravity
        pass

    sys.stdout.write("{}\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
