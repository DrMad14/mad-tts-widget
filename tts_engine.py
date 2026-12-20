"""Dual-backend sentence-chunked TTS engine with safe QThread lifecycle, retries & live controls."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import edge_tts
from PySide6.QtCore import QObject, QThread, QUrl, Signal
from PySide6.QtMultimedia import QAudioDevice, QAudioOutput, QMediaDevices, QMediaPlayer

from config_store import BASE_DIR, DEFAULT_PREVIEW_TEXT
from text_cleaner import detect_voice_for_text, split_for_tts

logger = logging.getLogger("agy_tts")

OFFLINE_WORKER = BASE_DIR / "offline_worker.py"
VOICES_CACHE_FILE = BASE_DIR / "data" / "voices_cache.json"


def load_cached_voices() -> list[dict[str, str]]:
    if not VOICES_CACHE_FILE.exists():
        return []
    try:
        data = json.loads(VOICES_CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


class FetchVoicesThread(QThread):
    """Fetches the full 300+ edge-tts voice catalog and caches it locally."""

    voices_loaded = Signal(list)
    failed = Signal(str)

    def run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            raw = loop.run_until_complete(
                asyncio.wait_for(edge_tts.list_voices(), timeout=15.0)
            )
            items: list[dict[str, str]] = []
            for v in raw:
                short = str(v.get("ShortName", ""))
                locale = str(v.get("Locale", ""))
                gender = str(v.get("Gender", ""))
                friendly = short.split("-")[-1].replace("Neural", "")
                items.append(
                    {
                        "id": short,
                        "locale": locale,
                        "gender": gender,
                        "label": f"{friendly} — {locale} ({gender})",
                    }
                )
            items.sort(key=lambda x: (x["locale"], x["label"]))
            VOICES_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            VOICES_CACHE_FILE.write_text(
                json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            self.voices_loaded.emit(items)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            loop.close()


class _EdgeProducerThread(QThread):
    """Synthesizes sentence chunks sequentially from start_idx via edge-tts with timeout & retries."""

    chunk_ready = Signal(int, int, str)  # gen_id, chunk_idx, path
    synthesis_finished = Signal(int)
    synthesis_failed = Signal(int, int, str)

    def __init__(
        self,
        gen_id: int,
        chunks: list[str],
        start_idx: int,
        voice: str,
        auto_detect_language: bool,
        language_voices: dict[str, str],
        chunk_timeout: float,
        chunk_retries: int,
        temp_dir: Path,
    ) -> None:
        super().__init__()
        self.gen_id = gen_id
        self.chunks = chunks
        self.start_idx = start_idx
        self.voice = voice
        self.auto_detect_language = auto_detect_language
        self.language_voices = dict(language_voices or {})
        self.chunk_timeout = max(3.0, float(chunk_timeout))
        self.chunk_retries = max(0, int(chunk_retries))
        self.temp_dir = temp_dir
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            for idx in range(self.start_idx, len(self.chunks)):
                if self._cancel_event.is_set():
                    return
                sentence = self.chunks[idx]
                out_path = self.temp_dir / f"chunk_{self.gen_id}_{idx:03d}.mp3"

                last_err: Exception | None = None
                succeeded = False
                for attempt in range(self.chunk_retries + 1):
                    if self._cancel_event.is_set():
                        return
                    try:
                        loop.run_until_complete(
                            asyncio.wait_for(
                                self._synth_one(sentence, out_path),
                                timeout=self.chunk_timeout,
                            )
                        )
                        if out_path.exists() and out_path.stat().st_size > 0:
                            succeeded = True
                            break
                        last_err = RuntimeError("Empty audio output")
                    except Exception as exc:
                        last_err = exc
                        if self._cancel_event.is_set():
                            return
                        logger.warning(
                            "edge-tts chunk %d attempt %d/%d failed: %s: %s",
                            idx,
                            attempt + 1,
                            self.chunk_retries + 1,
                            type(exc).__name__,
                            exc,
                        )
                        if attempt < self.chunk_retries:
                            # Short interruptible backoff
                            if self._cancel_event.wait(0.6 * (attempt + 1)):
                                return

                if self._cancel_event.is_set():
                    return
                if not succeeded:
                    self.synthesis_failed.emit(
                        self.gen_id, idx, str(last_err or "Synthesis failed")
                    )
                    return
                self.chunk_ready.emit(self.gen_id, idx, str(out_path))

            if not self._cancel_event.is_set():
                self.synthesis_finished.emit(self.gen_id)
        finally:
            loop.close()

    async def _synth_one(self, sentence: str, out_path: Path) -> None:
        target_voice = (
            detect_voice_for_text(sentence, self.voice, self.language_voices)
            if self.auto_detect_language
            else self.voice
        )
        communicate = edge_tts.Communicate(
            sentence,
            voice=target_voice,
            rate="+0%",
        )
        await communicate.save(str(out_path))


class ExportMp3Thread(QThread):
    """Exports full cleaned text (including mixed languages) to a single .mp3 file."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        text: str,
        voice: str,
        speed: float,
        out_path: Path,
        auto_detect_language: bool = True,
        language_voices: dict[str, str] | None = None,
    ) -> None:
        super().__init__()
        self.text = text
        self.voice = voice
        pct = int(round((speed - 1.0) * 100))
        self.rate = f"+{pct}%" if pct >= 0 else f"{pct}%"
        self.out_path = out_path
        self.auto_detect_language = auto_detect_language
        self.language_voices = dict(language_voices or {})

    def run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            self.out_path.parent.mkdir(parents=True, exist_ok=True)
            segments = split_for_tts(
                self.text, auto_detect_language=self.auto_detect_language, max_chars=500
            )
            if not segments:
                self.failed.emit("Nothing to export")
                return

            with self.out_path.open("wb") as out_f:
                for seg in segments:
                    target_voice = (
                        detect_voice_for_text(seg, self.voice, self.language_voices)
                        if self.auto_detect_language
                        else self.voice
                    )
                    tmp_seg = self.out_path.with_suffix(".part.mp3")
                    comm = edge_tts.Communicate(seg, voice=target_voice, rate=self.rate)
                    loop.run_until_complete(asyncio.wait_for(comm.save(str(tmp_seg)), timeout=25.0))
                    if tmp_seg.exists():
                        out_f.write(tmp_seg.read_bytes())
                        tmp_seg.unlink(missing_ok=True)

            if not self.out_path.exists() or self.out_path.stat().st_size == 0:
                self.failed.emit("Exported MP3 was empty")
                return
            self.finished_ok.emit(str(self.out_path))
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            loop.close()


class _OfflineSpeakerThread(QThread):
    """Plays sentence chunks sequentially using offline_worker.py (pyttsx3)."""

    chunk_started = Signal(int, int)
    finished_clean = Signal(int)
    failed = Signal(int, str)

    def __init__(
        self, gen_id: int, chunks: list[str], start_idx: int, speed: float, volume: float
    ) -> None:
        super().__init__()
        self.gen_id = gen_id
        self.chunks = chunks
        self.start_idx = start_idx
        self.speed = speed
        self.volume = volume
        self._cancel_event = threading.Event()
        self._pause_event = threading.Event()
        self._proc: subprocess.Popen[str] | None = None
        self._proc_lock = threading.Lock()

    def pause(self) -> None:
        self._pause_event.set()

    def resume(self) -> None:
        self._pause_event.clear()

    def cancel(self) -> None:
        self._cancel_event.set()
        self._pause_event.clear()
        with self._proc_lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except Exception:
                    pass

    def run(self) -> None:
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for idx in range(self.start_idx, len(self.chunks)):
            while self._pause_event.is_set() and not self._cancel_event.is_set():
                time.sleep(0.08)
            if self._cancel_event.is_set():
                return
            self.chunk_started.emit(self.gen_id, idx)
            try:
                cmd = (
                    [sys.executable, "--offline-worker"]
                    if getattr(sys, "frozen", False)
                    else [sys.executable, str(OFFLINE_WORKER)]
                )
                cmd.extend(["--speed", str(self.speed), "--volume", str(self.volume)])
                env = os.environ.copy()
                env["PYTHONIOENCODING"] = "utf-8"
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                    creationflags=creation_flags,
                )
                with self._proc_lock:
                    self._proc = proc
                _, stderr = proc.communicate(input=self.chunks[idx])
                with self._proc_lock:
                    self._proc = None
                if self._cancel_event.is_set():
                    return
                if proc.returncode != 0:
                    self.failed.emit(self.gen_id, stderr.strip() or "Offline TTS error")
                    return
            except Exception as exc:
                if not self._cancel_event.is_set():
                    self.failed.emit(self.gen_id, str(exc))
                return
        if not self._cancel_event.is_set():
            self.finished_clean.emit(self.gen_id)


class TTSEngine(QObject):
    """Coordinates dual-backend playback with safe QThread retirement, skip ±1 & scrubbing."""

    state_changed = Signal(str)           # "idle" | "loading" | "playing" | "paused"
    status_changed = Signal(str)          # human-readable status line
    engine_active = Signal(str)           # "edge-tts" | "windows-offline"
    error_occurred = Signal(str)
    playback_completed = Signal()         # emitted ONLY when playback finishes naturally
    progress_changed = Signal(float, int, int)  # (ratio 0..1, sentence 1-based, total)
    audio_devices_changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._gen_id = 0
        self._state = "idle"
        self._active_backend = "edge-tts"
        self._chunks: list[str] = []
        self._chunk_files: dict[int, Path] = {}
        self._current_idx = 0
        self._failed_from_idx: int | None = None
        self._pending_seek_frac: float | None = None
        self._voice = "en-US-AndrewMultilingualNeural"
        self._speed = 1.25
        self._volume = 1.0
        self._preferred_engine = "edge-tts"
        self._auto_detect_language = True
        self._language_voices: dict[str, str] = {}
        self._chunk_timeout = 15.0
        self._chunk_retries = 2
        self._audio_device_pref = "default"

        self._temp_dir = Path(tempfile.mkdtemp(prefix="agy_tts_"))
        self._synth_done = False

        self._media_devices = QMediaDevices(self)
        self._media_devices.audioOutputsChanged.connect(self._on_audio_devices_changed)

        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._audio_output.setVolume(self._volume)
        self._apply_audio_device()
        self._player.setAudioOutput(self._audio_output)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.errorOccurred.connect(self._on_media_error)

        self._edge_thread: _EdgeProducerThread | None = None
        self._offline_thread: _OfflineSpeakerThread | None = None
        self._retired_threads: list[QThread] = []

    @property
    def state(self) -> str:
        return self._state

    def _set_state(self, state: str, status: str) -> None:
        self._state = state
        self.state_changed.emit(state)
        self.status_changed.emit(status)

    def _retire_thread(self, thread: QThread | None, wait_ms: int = 120) -> None:
        """Safely cancel and keep a QThread alive until finished so Qt never crashes."""
        if thread is None:
            return
        try:
            cancel_fn = getattr(thread, "cancel", None)
            if callable(cancel_fn):
                cancel_fn()
        except Exception:
            pass
        if not thread.isRunning():
            thread.deleteLater()
            return
        self._retired_threads.append(thread)

        def _cleanup(t=thread) -> None:
            try:
                self._retired_threads.remove(t)
            except ValueError:
                pass
            t.deleteLater()

        thread.finished.connect(_cleanup)
        thread.wait(wait_ms)

    def speak(
        self,
        text: str,
        engine: str,
        voice: str,
        speed: float,
        volume: int = 100,
        auto_detect_language: bool = True,
        language_voices: dict[str, str] | None = None,
        chunk_max_chars: int = 240,
        chunk_timeout: float = 15.0,
        chunk_retries: int = 2,
    ) -> None:
        """Stop any active playback immediately and speak the provided text."""
        self.stop(quiet=True)
        max_c = max(80, int(chunk_max_chars))
        chunks = split_for_tts(
            text,
            auto_detect_language=auto_detect_language,
            max_chars=max_c,
            first_chunk_max_chars=min(max_c, 110),
        )
        if not chunks:
            self._set_state("idle", "Nothing to read")
            return

        self._gen_id += 1
        self._chunks = chunks
        self._chunk_files = {}
        self._current_idx = 0
        self._failed_from_idx = None
        self._pending_seek_frac = None
        self._preferred_engine = engine
        self._voice = voice
        self._speed = speed
        self._auto_detect_language = auto_detect_language
        self._language_voices = dict(language_voices or {})
        self._chunk_timeout = max(3.0, float(chunk_timeout))
        self._chunk_retries = max(0, int(chunk_retries))
        self._volume = max(0.0, min(1.0, volume / 100.0))
        self._audio_output.setVolume(self._volume)
        self._apply_audio_device()
        self.progress_changed.emit(0.0, 1, len(chunks))

        if engine == "windows-offline":
            self._start_offline(self._gen_id, 0, speed, fallback=False)
        else:
            self._start_edge(self._gen_id, 0, voice)

    @staticmethod
    def _voice_script(voice_id: str) -> str:
        prefix = (voice_id or "").split("-")[0].lower()
        return {
            "bn": "bengali",
            "hi": "devanagari",
            "mr": "devanagari",
            "ne": "devanagari",
            "sa": "devanagari",
            "ar": "arabic",
            "ja": "japanese",
            "ko": "korean",
            "zh": "cjk",
            "ru": "cyrillic",
            "uk": "cyrillic",
            "bg": "cyrillic",
        }.get(prefix, "latin")

    def preview_voice(
        self,
        voice: str,
        speed: float,
        volume: int = 100,
        text: str | None = None,
        auto_detect_language: bool = True,
        language_voices: dict[str, str] | None = None,
        chunk_timeout: float = 8.0,
        chunk_retries: int = 1,
    ) -> None:
        sample = (text or "").strip() or DEFAULT_PREVIEW_TEXT
        own_script = self._voice_script(voice)
        effective_lv = dict(language_voices or {})
        effective_lv.pop(own_script, None)
        self.speak(
            sample,
            engine="edge-tts",
            voice=voice,
            speed=speed,
            volume=volume,
            auto_detect_language=auto_detect_language,
            language_voices=effective_lv,
            chunk_timeout=chunk_timeout,
            chunk_retries=chunk_retries,
        )

    def set_speed(self, speed: float) -> None:
        """Apply new playback speed immediately, even mid-sentence."""
        self._speed = speed
        if self._active_backend == "edge-tts":
            self._player.setPlaybackRate(speed)
        elif self._offline_thread:
            self._offline_thread.speed = speed

    def set_volume(self, pct: int) -> None:
        """Apply new volume (0..100) immediately."""
        self._volume = max(0.0, min(1.0, pct / 100.0))
        self._audio_output.setVolume(self._volume)
        if self._offline_thread:
            self._offline_thread.volume = self._volume

    @staticmethod
    def list_audio_devices() -> list[tuple[str, str]]:
        devices: list[tuple[str, str]] = [("default", "Windows Default (Auto)")]
        seen: set[str] = set()
        for dev in QMediaDevices.audioOutputs():
            desc = dev.description().strip()
            if desc and desc not in seen:
                seen.add(desc)
                devices.append((desc, desc))
        return devices

    def set_audio_device(self, pref: str) -> None:
        self._audio_device_pref = pref or "default"
        self._apply_audio_device()

    def _on_audio_devices_changed(self) -> None:
        self._apply_audio_device()
        self.audio_devices_changed.emit()

    def _apply_audio_device(self) -> None:
        try:
            target: QAudioDevice | None = None
            if self._audio_device_pref != "default":
                for dev in QMediaDevices.audioOutputs():
                    if dev.description().strip() == self._audio_device_pref:
                        target = dev
                        break
            if target is None:
                target = QMediaDevices.defaultAudioOutput()
            if target is not None and not target.isNull():
                self._audio_output.setDevice(target)
        except Exception as exc:
            logger.warning("Failed to switch audio device: %s", exc)

    def pause(self) -> None:
        """Pause playback if currently playing (no-op otherwise)."""
        if self._state == "playing":
            if self._active_backend == "edge-tts":
                self._player.pause()
            elif self._offline_thread:
                self._offline_thread.pause()
            self._set_state("paused", "Paused")

    def toggle_pause(self) -> None:
        if self._state == "playing":
            self.pause()
        elif self._state == "paused":
            if self._active_backend == "edge-tts":
                self._player.play()
            elif self._offline_thread:
                self._offline_thread.resume()
            self._set_state("playing", f"Speaking ({self._active_backend})")

    def skip_next(self) -> None:
        if not self._chunks or self._state == "idle":
            return
        nxt = self._current_idx + 1
        if nxt >= len(self._chunks):
            self.stop(quiet=True)
            self._set_state("idle", "Ready")
            self.progress_changed.emit(0.0, 0, 0)
            self.playback_completed.emit()
            return
        self._jump_to_chunk(nxt)

    def skip_prev(self) -> None:
        if not self._chunks or self._state == "idle":
            return
        prev_idx = max(0, self._current_idx - 1)
        self._jump_to_chunk(prev_idx)

    def seek_to_ratio(self, ratio: float) -> None:
        if not self._chunks or self._state == "idle":
            return
        ratio = max(0.0, min(0.999, float(ratio)))
        total = len(self._chunks)
        exact = ratio * total
        idx = min(total - 1, int(exact))
        frac = exact - idx
        self._jump_to_chunk(idx, sub_frac=frac)

    def _jump_to_chunk(self, idx: int, sub_frac: float = 0.0) -> None:
        self._current_idx = idx
        self._pending_seek_frac = sub_frac if sub_frac > 0.02 else None
        total = len(self._chunks)
        self.progress_changed.emit(idx / max(1, total), idx + 1, total)

        if self._active_backend == "windows-offline":
            self._retire_thread(self._offline_thread, wait_ms=200)
            self._offline_thread = None
            self._start_offline(self._gen_id, idx, self._speed, fallback=False)
            return

        if idx in self._chunk_files and self._chunk_files[idx].exists():
            self._play_chunk(idx)
        else:
            self._failed_from_idx = None
            self._retire_thread(self._edge_thread, wait_ms=150)
            self._edge_thread = None
            self._player.stop()
            self._player.setSource(QUrl())
            self._start_edge(self._gen_id, idx, self._voice)

    def stop(self, quiet: bool = False) -> None:
        self._gen_id += 1
        self._retire_thread(self._edge_thread, wait_ms=120)
        self._edge_thread = None

        self._retire_thread(self._offline_thread, wait_ms=200)
        self._offline_thread = None

        self._player.stop()
        self._player.setSource(QUrl())
        self._chunks = []
        self._chunk_files = {}
        self._current_idx = 0
        self._failed_from_idx = None
        self._pending_seek_frac = None
        self._synth_done = False
        self._cleanup_temp_files()

        if not quiet:
            self.progress_changed.emit(0.0, 0, 0)
            self._set_state("idle", "Ready")

    def shutdown(self) -> None:
        self.stop(quiet=True)
        for t in list(self._retired_threads):
            try:
                t.wait(400)
            except Exception:
                pass
        try:
            self._temp_dir.rmdir()
        except Exception:
            pass

    def _start_edge(self, gen_id: int, start_idx: int, voice: str) -> None:
        self._active_backend = "edge-tts"
        self._synth_done = False
        self._failed_from_idx = None
        self.engine_active.emit("edge-tts")
        self._set_state("loading", "Preparing neural voice…")

        thread = _EdgeProducerThread(
            gen_id,
            self._chunks,
            start_idx,
            voice,
            self._auto_detect_language,
            self._language_voices,
            self._chunk_timeout,
            self._chunk_retries,
            self._temp_dir,
        )
        thread.chunk_ready.connect(self._on_edge_chunk)
        thread.synthesis_finished.connect(self._on_edge_synth_done)
        thread.synthesis_failed.connect(self._on_edge_failed)
        self._edge_thread = thread
        thread.start()

    def _on_edge_chunk(self, gen_id: int, idx: int, file_path: str) -> None:
        if gen_id != self._gen_id:
            return
        self._chunk_files[idx] = Path(file_path)
        if self._state == "loading" and idx == self._current_idx:
            self._play_chunk(idx)

    def _on_edge_synth_done(self, gen_id: int) -> None:
        if gen_id != self._gen_id:
            return
        self._synth_done = True
        if (
            self._current_idx >= len(self._chunks)
            and self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState
            and self._state != "paused"
        ):
            self._cleanup_temp_files()
            self.progress_changed.emit(0.0, 0, 0)
            self._set_state("idle", "Ready")
            self.playback_completed.emit()

    def _on_edge_failed(self, gen_id: int, chunk_idx: int, reason: str) -> None:
        if gen_id != self._gen_id:
            return
        logger.warning("Edge chunk %d failed (%s)", chunk_idx, reason)
        self._failed_from_idx = chunk_idx
        # Only switch immediately if playback is currently waiting on this chunk!
        # Otherwise let already-synthesized chunks finish speaking cleanly first.
        if self._state == "loading" or self._current_idx >= chunk_idx:
            self._player.stop()
            self._player.setSource(QUrl())
            self._start_offline(gen_id, self._current_idx, self._speed, fallback=True)

    def _play_chunk(self, idx: int) -> None:
        total = len(self._chunks)
        if idx >= total:
            self._player.setSource(QUrl())
            self._cleanup_temp_files()
            self.progress_changed.emit(0.0, 0, 0)
            self._set_state("idle", "Ready")
            self.playback_completed.emit()
            return

        path = self._chunk_files.get(idx)
        if not path or not path.exists():
            if self._failed_from_idx is not None and idx >= self._failed_from_idx:
                self._player.stop()
                self._player.setSource(QUrl())
                self._start_offline(self._gen_id, idx, self._speed, fallback=True)
                return
            self._set_state("loading", f"Buffering sentence {idx + 1}/{total}…")
            return

        self._current_idx = idx
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.setPlaybackRate(self._speed)
        self._player.play()
        self._set_state("playing", f"Speaking ({idx + 1}/{total})")

    def _on_duration_changed(self, duration: int) -> None:
        if self._pending_seek_frac is not None and duration > 0:
            target_ms = int(duration * self._pending_seek_frac)
            self._pending_seek_frac = None
            self._player.setPosition(target_ms)

    def _on_position_changed(self, pos: int) -> None:
        if not self._chunks or self._state not in ("playing", "paused"):
            return
        dur = self._player.duration()
        frac = (pos / dur) if dur > 0 else 0.0
        total = len(self._chunks)
        overall = min(1.0, (self._current_idx + frac) / total)
        self.progress_changed.emit(overall, self._current_idx + 1, total)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            nxt = self._current_idx + 1
            self._current_idx = nxt
            self._play_chunk(nxt)

    def _on_media_error(self, _error: QMediaPlayer.Error, error_str: str) -> None:
        logger.error("QMediaPlayer error on chunk %d: %s", self._current_idx, error_str)
        self.error_occurred.emit(error_str)
        if self._chunks and self._current_idx < len(self._chunks):
            self._player.stop()
            self._player.setSource(QUrl())
            self._start_offline(self._gen_id, self._current_idx, self._speed, fallback=True)
        else:
            self.stop()

    def _start_offline(
        self, gen_id: int, start_idx: int, speed: float, fallback: bool
    ) -> None:
        self._active_backend = "windows-offline"
        self.engine_active.emit("windows-offline")
        label = "Offline fallback active" if fallback else "Speaking (Windows Offline)"
        self._set_state("playing", label)

        thread = _OfflineSpeakerThread(
            gen_id, self._chunks, start_idx, speed, self._volume
        )
        thread.chunk_started.connect(self._on_offline_chunk)
        thread.finished_clean.connect(self._on_offline_done)
        thread.failed.connect(self._on_offline_failed)
        self._offline_thread = thread
        thread.start()

    def _on_offline_chunk(self, gen_id: int, idx: int) -> None:
        if gen_id == self._gen_id and self._chunks:
            self._current_idx = idx
            total = len(self._chunks)
            self.progress_changed.emit(idx / total, idx + 1, total)

    def _on_offline_done(self, gen_id: int) -> None:
        if gen_id == self._gen_id:
            self.progress_changed.emit(0.0, 0, 0)
            self._set_state("idle", "Ready")
            self.playback_completed.emit()

    def _on_offline_failed(self, gen_id: int, reason: str) -> None:
        if gen_id == self._gen_id:
            logger.error("Offline TTS failed: %s", reason)
            self.error_occurred.emit(reason)
            self.progress_changed.emit(0.0, 0, 0)
            self._set_state("idle", "TTS error (see app.log)")

    def _cleanup_temp_files(self) -> None:
        for f in self._temp_dir.glob("chunk_*.mp3"):
            try:
                f.unlink()
            except Exception:
                pass
