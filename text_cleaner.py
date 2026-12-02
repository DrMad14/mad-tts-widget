"""Pure-stdlib text cleaning and sentence chunking for natural TTS playback."""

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


def clean_for_speech(text: str) -> str:
    """Strip markdown, code blocks, and raw URLs into clean spoken prose."""
    if not text or not isinstance(text, str):
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")

    # Replace fenced code blocks with a brief spoken cue
    cleaned = _FENCED_CODE_RE.sub(" Code block omitted. ", cleaned)

    # Convert markdown links [label](url) -> label
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)

    # Remove raw URLs
    cleaned = _RAW_URL_RE.sub("", cleaned)

    # Keep inline code text without backticks
    cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)

    # Strip table separator rows and pipe characters
    cleaned = _TABLE_SEP_RE.sub("", cleaned)
    cleaned = cleaned.replace("|", ", ")

    # Strip headings, blockquotes, horizontal rules, bullets
    cleaned = _HEADING_RE.sub("", cleaned)
    cleaned = _BLOCKQUOTE_RE.sub("", cleaned)
    cleaned = _HR_RE.sub("", cleaned)
    cleaned = _BULLET_RE.sub("", cleaned)

    # Strip bold/italic/strikethrough markers
    for marker in ("***", "___", "**", "__", "~~", "*"):
        cleaned = cleaned.replace(marker, "")

    # Strip simple HTML tags
    cleaned = _HTML_TAG_RE.sub("", cleaned)

    # Normalize whitespace and punctuation spacing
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


def split_sentences(text: str, max_chars: int = 240) -> list[str]:
    """Split cleaned text into speakable sentence chunks for fast startup."""
    text = " ".join(text.split())
    if not text:
        return []

    raw_parts = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""

    for part in raw_parts:
        part = part.strip()
        if not part:
            continue
        if len(part) > max_chars:
            # Break long run-on sentences at commas/semicolons or word boundaries
            sub_parts = re.split(r"(?<=[,;:])\s+", part)
            for sub in sub_parts:
                if len(sub) <= max_chars:
                    if current and len(current) + 1 + len(sub) <= max_chars:
                        current = f"{current} {sub}"
                    else:
                        if current:
                            chunks.append(current)
                        current = sub
                else:
                    words = sub.split()
                    for w in words:
                        if not current:
                            current = w
                        elif len(current) + 1 + len(w) <= max_chars:
                            current = f"{current} {w}"
                        else:
                            chunks.append(current)
                            current = w
        elif current and len(current) + 1 + len(part) <= max_chars:
            current = f"{current} {part}"
        else:
            if current:
                chunks.append(current)
            current = part

    if current:
        chunks.append(current)
    return chunks
