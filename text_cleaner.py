"""Pure-stdlib text cleaning, script splitting, and sentence chunking for natural TTS."""

from __future__ import annotations

import re

_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_RAW_URL_RE = re.compile(r"(?:https?|file)://[^\s<>)\]]+")
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\(?:[^\s<>\"'|?*]+\\)*[^\s<>\"'|?*]+")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_BLOCKQUOTE_RE = re.compile(r"^\s*>\s?", re.MULTILINE)
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+", re.MULTILINE)
_HR_RE = re.compile(r"^\s*(?:---|\*\*\*|___)\s*$", re.MULTILINE)
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*$", re.MULTILINE)
_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_for_speech(
    text: str,
    omit_code_blocks: bool = True,
    strip_urls: bool = True,
    strip_markdown: bool = True,
) -> str:
    """Strip markdown, code blocks, and raw URLs into clean spoken prose."""
    if not text or not isinstance(text, str):
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")

    if omit_code_blocks:
        cleaned = _FENCED_CODE_RE.sub(" Code block omitted. ", cleaned)

    if strip_markdown:
        cleaned = _MD_LINK_RE.sub(r"\1", cleaned)

    if strip_urls:
        cleaned = _RAW_URL_RE.sub("", cleaned)

    if strip_markdown:
        cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)
        cleaned = _TABLE_SEP_RE.sub("", cleaned)
        cleaned = cleaned.replace("|", ", ")
        cleaned = _HEADING_RE.sub("", cleaned)
        cleaned = _BLOCKQUOTE_RE.sub("", cleaned)
        cleaned = _HR_RE.sub("", cleaned)
        cleaned = _BULLET_RE.sub("", cleaned)
        for marker in ("***", "___", "**", "__", "~~", "*"):
            cleaned = cleaned.replace(marker, "")
        cleaned = _HTML_TAG_RE.sub("", cleaned)

    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    lines = [_MULTI_SPACE_RE.sub(" ", ln).strip() for ln in cleaned.splitlines()]
    lines = [ln for ln in lines if ln]
    result = " ".join(lines)
    result = re.sub(r"\s+([,.;:!?])", r"\1", result)
    result = re.sub(r"(?:,\s*){2,}", ", ", result)
    return result.strip()


def make_preview(text: str, max_len: int = 40) -> str:
    """Return a single-line preview snippet truncated cleanly."""
    single = " ".join(text.split())
    if len(single) <= max_len:
        return single
    return single[: max_len - 1].rstrip() + "…"


def split_sentences(
    text: str,
    max_chars: int = 240,
    first_chunk_max_chars: int | None = None,
) -> list[str]:
    """Split cleaned text into speakable sentence chunks for fast startup."""
    text = " ".join(text.split())
    if not text:
        return []

    first_limit = (
        min(max_chars, max(40, int(first_chunk_max_chars)))
        if first_chunk_max_chars is not None
        else max_chars
    )

    def _limit() -> int:
        return first_limit if not chunks else max_chars

    raw_parts = re.split(r"(?<=[.!?।。！？])\s+", text)
    chunks: list[str] = []
    current = ""

    for part in raw_parts:
        part = part.strip()
        if not part:
            continue
        limit = _limit()
        if len(part) > limit:
            sub_parts = re.split(r"(?<=[,;:])\s+", part)
            for sub in sub_parts:
                limit = _limit()
                if len(sub) <= limit:
                    if current and len(current) + 1 + len(sub) <= limit:
                        current = f"{current} {sub}"
                    else:
                        if current:
                            chunks.append(current)
                        current = sub
                else:
                    words = sub.split()
                    for w in words:
                        limit = _limit()
                        if not current:
                            current = w
                        elif len(current) + 1 + len(w) <= limit:
                            current = f"{current} {w}"
                        else:
                            chunks.append(current)
                            current = w
        elif current and len(current) + 1 + len(part) <= limit:
            current = f"{current} {part}"
        else:
            if current:
                chunks.append(current)
            current = part

    if current:
        chunks.append(current)
    return chunks


_SCRIPT_VOICES: list[tuple[str, tuple[int, int], str, str]] = [
    ("bengali", (0x0980, 0x09FF), "bn-BD-PradeepNeural", "bn-BD-NabanitaNeural"),
    ("devanagari", (0x0900, 0x097F), "hi-IN-MadhurNeural", "hi-IN-SwaraNeural"),
    ("arabic", (0x0600, 0x06FF), "ar-SA-HamedNeural", "ar-SA-ZariyahNeural"),
    ("japanese", (0x3040, 0x30FF), "ja-JP-KeitaNeural", "ja-JP-NanamiNeural"),
    ("korean", (0xAC00, 0xD7AF), "ko-KR-InJoonNeural", "ko-KR-SunHiNeural"),
    ("cjk", (0x4E00, 0x9FFF), "zh-CN-YunxiNeural", "zh-CN-XiaoxiaoNeural"),
    ("cyrillic", (0x0400, 0x04FF), "ru-RU-DmitryNeural", "ru-RU-SvetlanaNeural"),
]

_MALE_VOICE_HINTS = (
    "andrew",
    "brian",
    "ryan",
    "pradeep",
    "guy",
    "christopher",
    "eric",
    "roger",
)


def _char_script(ch: str) -> str | None:
    cp = ord(ch)
    for name, (lo, hi), _, _ in _SCRIPT_VOICES:
        if lo <= cp <= hi:
            return name
    if ch.isalpha():
        return "latin"
    return None


def split_by_script(text: str) -> list[str]:
    """Split mixed-language text into contiguous script runs (e.g. English + Bangla)."""
    if not text.strip():
        return []
    runs: list[str] = []
    buf: list[str] = []
    cur_script: str | None = None

    for ch in text:
        sc = _char_script(ch)
        if sc is not None:
            if cur_script is not None and sc != cur_script:
                seg = "".join(buf).strip()
                if seg and any(c.isalnum() for c in seg):
                    runs.append(seg)
                buf = [ch]
            else:
                buf.append(ch)
            cur_script = sc
        else:
            buf.append(ch)

    tail = "".join(buf).strip()
    if tail and any(c.isalnum() for c in tail):
        runs.append(tail)
    elif tail and runs:
        runs[-1] = f"{runs[-1]}{tail}"
    return runs


def split_for_tts(
    text: str,
    auto_detect_language: bool = True,
    max_chars: int = 240,
    first_chunk_max_chars: int | None = None,
) -> list[str]:
    """Split text into sentences and, when auto-detect is on, script-homogeneous runs."""
    sentences = split_sentences(
        text,
        max_chars=max_chars,
        first_chunk_max_chars=first_chunk_max_chars,
    )
    if not auto_detect_language:
        return [s for s in sentences if any(c.isalnum() for c in s)]
    out: list[str] = []
    for sent in sentences:
        runs = split_by_script(sent)
        if runs:
            out.extend(runs)
        elif sent.strip() and any(c.isalnum() for c in sent):
            out.append(sent.strip())
    return out


def detect_script(text: str) -> str:
    """Return the dominant script key ('bengali', 'devanagari', ..., or 'latin')."""
    if not text:
        return "latin"
    counts = {name: 0 for name, *_ in _SCRIPT_VOICES}
    alpha_total = 0
    for ch in text:
        if ch.isalpha():
            alpha_total += 1
        cp = ord(ch)
        for name, (lo, hi), _, _ in _SCRIPT_VOICES:
            if lo <= cp <= hi:
                counts[name] += 1
                break

    if alpha_total == 0:
        return "latin"

    best_name, best_count = max(counts.items(), key=lambda kv: kv[1])
    ratio = best_count / alpha_total
    if (best_count >= 2 and ratio >= 0.30) or (best_count >= 3 and ratio >= 0.15):
        return best_name
    return "latin"


def detect_voice_for_text(
    text: str,
    default_voice: str,
    language_voices: dict[str, str] | None = None,
) -> str:
    """Detect dominant script and route to user custom profile or built-in neural voice."""
    if not text:
        return default_voice

    script = detect_script(text)
    if language_voices:
        custom = str(language_voices.get(script, "")).strip()
        if custom:
            return custom

    if script != "latin":
        is_male = any(h in default_voice.lower() for h in _MALE_VOICE_HINTS)
        for name, _, male_v, female_v in _SCRIPT_VOICES:
            if name == script:
                return male_v if is_male else female_v

    return default_voice
