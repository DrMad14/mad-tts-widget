"""Isolated offline Windows SAPI5 TTS worker subprocess via pyttsx3."""

from __future__ import annotations

import argparse
import sys

import pyttsx3


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--volume", type=float, default=1.0)
    args = parser.parse_args()

    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    text = sys.stdin.read().strip()
    if not text:
        return 0

    engine = pyttsx3.init()
    base_rate = engine.getProperty("rate") or 200
    engine.setProperty("rate", max(90, int(base_rate * args.speed)))
    engine.setProperty("volume", max(0.0, min(1.0, args.volume)))
    engine.say(text)
    engine.runAndWait()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
