"""Windows utilities: taskbar z-order, fullscreen, Antigravity focus, and media keys."""

from __future__ import annotations

import ctypes
import json
import os
import threading
import urllib.request
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from PySide6.QtGui import QScreen
from pynput import keyboard

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32

_IGNORED_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
}

_HWND_TOPMOST = ctypes.c_void_p(-1)
_HWND_NOTOPMOST = ctypes.c_void_p(-2)
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_GW_HWNDPREV = 3
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_TASKBAR_CLASSES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")

_user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint,
]
_user32.SetWindowPos.restype = wintypes.BOOL
_user32.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
_user32.GetWindow.restype = wintypes.HWND
_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _rects_overlap(a: wintypes.RECT, b: wintypes.RECT) -> bool:
    return (
        a.left < b.right
        and a.right > b.left
        and a.top < b.bottom
        and a.bottom > b.top
    )


def _is_covered_by_taskbar(hwnd: int) -> bool:
    """Return True if a taskbar/shell window is active or sits above hwnd."""
    buf = ctypes.create_unicode_buffer(64)
    fg = _user32.GetForegroundWindow()
    if fg and _user32.GetClassNameW(fg, buf, 64):
        if "tray" in buf.value.lower():
            return True

    my_rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(my_rect)):
        return False

    cur = _user32.GetWindow(hwnd, _GW_HWNDPREV)
    other_rect = wintypes.RECT()
    steps = 0
    while cur and steps < 512:
        if _user32.IsWindowVisible(cur) and _user32.GetWindowRect(
            cur, ctypes.byref(other_rect)
        ):
            if _rects_overlap(my_rect, other_rect) and _user32.GetClassNameW(
                cur, buf, 64
            ):
                cls = buf.value.lower()
                if "tray" in cls or cls == "windows.ui.core.corewindow":
                    return True
        cur = _user32.GetWindow(cur, _GW_HWNDPREV)
        steps += 1
    return False


def raise_above_taskbar(hwnd: int, force: bool = False) -> bool:
    """Keep a docked bar above Windows 11 taskbar without stealing focus."""
    try:
        if not hwnd:
            return False
        if not force and not _is_covered_by_taskbar(hwnd):
            return True
        flags = _SWP_NOSIZE | _SWP_NOMOVE | _SWP_NOACTIVATE
        _user32.SetWindowPos(hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        ok = _user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, 0, 0, 0, 0, flags | _SWP_SHOWWINDOW
        )
        return bool(ok)
    except Exception:
        return False


def is_antigravity_foreground() -> bool:
    """Return True if Antigravity (or Mad TTS Widget itself) is the foreground window."""
    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return False

        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return True

        title_buf = ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(hwnd, title_buf, 256)
        if "antigravity" in title_buf.value.lower():
            return True

        hproc = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if hproc:
            try:
                exe_buf = ctypes.create_unicode_buffer(512)
                size = wintypes.DWORD(512)
                if _kernel32.QueryFullProcessImageNameW(
                    hproc, 0, exe_buf, ctypes.byref(size)
                ):
                    exe_name = os.path.basename(exe_buf.value).lower()
                    if "antigravity" in exe_name or exe_name.startswith("agy"):
                        return True
            finally:
                _kernel32.CloseHandle(hproc)
        return False
    except Exception:
        return False


def is_foreground_fullscreen() -> bool:
    """Return True if a non-shell foreground window covers its entire monitor."""
    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return False

        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False

        cls_buf = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(hwnd, cls_buf, 64)
        if cls_buf.value in _IGNORED_CLASSES:
            return False

        rect = wintypes.RECT()
        if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False

        hmon = _user32.MonitorFromWindow(hwnd, 2)
        if not hmon:
            return False
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not _user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False

        m = mi.rcMonitor
        return (
            rect.left <= m.left
            and rect.top <= m.top
            and rect.right >= m.right
            and rect.bottom >= m.bottom
        )
    except Exception:
        return False


def get_taskbar_band(screen: QScreen) -> tuple[int, int, int, int]:
    """Return (x_left, y_top, width, height) of the taskbar strip on a Qt QScreen."""
    full = screen.geometry()
    avail = screen.availableGeometry()

    if avail.bottom() < full.bottom():
        h = full.bottom() - avail.bottom()
        return (full.left(), avail.bottom() + 1, full.width(), max(32, h))
    if avail.top() > full.top():
        h = avail.top() - full.top()
        return (full.left(), full.top(), full.width(), max(32, h))
    return (full.left(), full.bottom() - 40, full.width(), 40)


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VAL_NAME = "Mad TTS Widget"


def is_startup_enabled() -> bool:
    """Return True if Mad TTS Widget is registered in HKCU\\...\\Run."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, _RUN_VAL_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_startup_enabled(enabled: bool, exe_path: Path) -> bool:
    """Register or remove Mad TTS Widget in HKCU\\...\\Run for Task Manager Startup apps."""
    try:
        # Clean up any legacy Startup-folder shortcuts to avoid duplicate launches
        startup_dir = (
            Path(os.environ.get("APPDATA", ""))
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Startup"
        )
        for legacy in ("AgyTTSWidget.lnk", "MadTTSWidget.lnk"):
            p = startup_dir / legacy
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            if enabled:
                winreg.SetValueEx(k, _RUN_VAL_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
            else:
                try:
                    winreg.DeleteValue(k, _RUN_VAL_NAME)
                except FileNotFoundError:
                    pass
        return is_startup_enabled() == enabled
    except Exception:
        return False


def send_ctrl_c() -> None:
    """Synthesize Ctrl+C to copy currently highlighted text in the foreground window."""
    try:
        vk_ctrl = 0x11
        vk_c = 0x43
        keyeventf_keyup = 0x0002
        _user32.keybd_event(vk_ctrl, 0, 0, 0)
        _user32.keybd_event(vk_c, 0, 0, 0)
        _user32.keybd_event(vk_c, 0, keyeventf_keyup, 0)
        _user32.keybd_event(vk_ctrl, 0, keyeventf_keyup, 0)
    except Exception:
        pass


class SingleInstanceGuard:
    """Named Windows mutex preventing duplicate app/tray instances."""

    def __init__(self, name: str = "Local\\MadSoftware.MadTTSWidget.SingleInstance") -> None:
        self._handle = None
        self.already_running = False
        try:
            _kernel32.CreateMutexW.argtypes = [
                ctypes.c_void_p,
                wintypes.BOOL,
                wintypes.LPCWSTR,
            ]
            _kernel32.CreateMutexW.restype = wintypes.HANDLE
            self._handle = _kernel32.CreateMutexW(None, False, name)
            if _kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
                self.already_running = True
        except Exception:
            self.already_running = False

    def release(self) -> None:
        if self._handle:
            try:
                _kernel32.CloseHandle(self._handle)
            except Exception:
                pass
            self._handle = None


def notify_existing_instance(port: int) -> None:
    """Ask an already-running widget instance to show/focus itself."""
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/show",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=0.35):
            pass
    except Exception:
        pass


def fetch_latest_github_release(repo: str) -> tuple[str, str]:
    """Return (tag_name, html_url) for the latest GitHub release."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={
            "User-Agent": "MadTTSWidget",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=4.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(data.get("tag_name", "")), str(data.get("html_url", ""))


_SPECIAL_VK: dict[str, int] = {
    "<space>": 0x20,
    "<enter>": 0x0D,
    "<tab>": 0x09,
    "<backspace>": 0x08,
    "<delete>": 0x2E,
    "<insert>": 0x2D,
    "<home>": 0x24,
    "<end>": 0x23,
    "<page_up>": 0x21,
    "<page_down>": 0x22,
    "<up>": 0x26,
    "<down>": 0x28,
    "<left>": 0x25,
    "<right>": 0x27,
    "<pause>": 0x13,
    "<print_screen>": 0x2C,
    "<scroll_lock>": 0x91,
    "`": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
}
for _i in range(1, 25):
    _SPECIAL_VK[f"<f{_i}>"] = 0x70 + _i - 1
for _i in range(10):
    _SPECIAL_VK[f"<num{_i}>"] = 0x60 + _i

_MOD_NAMES = {"<ctrl>", "<alt>", "<shift>", "<win>"}


def parse_hotkey(combo: str) -> tuple[frozenset[str], int] | None:
    """Parse a hotkey string (e.g., '<ctrl>+<shift>+l' or '<f9>' or 'q') -> (mods, vk)."""
    if not combo or not isinstance(combo, str):
        return None
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        return None

    mods: set[str] = set()
    key_tok = ""
    for p in parts:
        if p in _MOD_NAMES:
            mods.add(p)
        else:
            key_tok = p

    if not key_tok:
        return None

    vk: int | None = None
    if len(key_tok) == 1 and "a" <= key_tok <= "z":
        vk = ord(key_tok.upper())
    elif len(key_tok) == 1 and "0" <= key_tok <= "9":
        vk = ord(key_tok)
    elif key_tok in _SPECIAL_VK:
        vk = _SPECIAL_VK[key_tok]
    elif key_tok.startswith("<vk:") and key_tok.endswith(">"):
        try:
            vk = int(key_tok[4:-1])
        except ValueError:
            vk = None

    if vk is None:
        return None
    return (frozenset(mods), vk)


class GlobalHotkeyManager:
    """Pure-VK Windows global hotkey manager with atomic live re-binding."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._bindings: dict[tuple[frozenset[str], int], Callable[[], None]] = {}
        self._paused = False
        self._listener: keyboard.Listener | None = None

    def start(self) -> None:
        if self._listener is not None:
            return
        self._listener = keyboard.Listener(on_press=self._handle_press)
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused

    def set_bindings(self, mapping: dict[str, Callable[[], None]]) -> None:
        parsed: dict[tuple[frozenset[str], int], Callable[[], None]] = {}
        for combo, cb in mapping.items():
            res = parse_hotkey(combo)
            if res is not None:
                parsed[res] = cb
        with self._lock:
            self._bindings = parsed

    @staticmethod
    def _current_mods() -> frozenset[str]:
        mods: set[str] = set()
        if _user32.GetAsyncKeyState(0x11) & 0x8000:  # VK_CONTROL
            mods.add("<ctrl>")
        if _user32.GetAsyncKeyState(0x12) & 0x8000:  # VK_MENU (Alt)
            mods.add("<alt>")
        if _user32.GetAsyncKeyState(0x10) & 0x8000:  # VK_SHIFT
            mods.add("<shift>")
        if (_user32.GetAsyncKeyState(0x5B) & 0x8000) or (
            _user32.GetAsyncKeyState(0x5C) & 0x8000
        ):  # VK_LWIN / VK_RWIN
            mods.add("<win>")
        return frozenset(mods)

    @staticmethod
    def _extract_vk(key) -> int | None:
        vk = getattr(key, "vk", None)
        if isinstance(vk, int):
            return vk
        val = getattr(key, "value", None)
        vk = getattr(val, "vk", None)
        return vk if isinstance(vk, int) else None

    def _handle_press(self, key) -> None:
        try:
            vk = self._extract_vk(key)
            if vk is None:
                return
            mods = self._current_mods()
            with self._lock:
                if self._paused:
                    return
                cb = self._bindings.get((mods, vk))
            if cb:
                cb()
        except Exception:
            pass


class MediaKeyListener:
    """Hardware keyboard media key listener with double-press Play & hold Next/Prev."""

    DOUBLE_PRESS_SEC = 0.28
    HOLD_SEC = 0.45

    def __init__(
        self,
        on_play_pause_single: Callable[[], None],
        on_play_pause_double: Callable[[], None],
        on_stop: Callable[[], None],
        on_next_tap: Callable[[], None],
        on_next_hold: Callable[[], None],
        on_prev_tap: Callable[[], None],
        on_prev_hold: Callable[[], None],
        is_active: Callable[[], bool],
    ) -> None:
        self._on_play_single = on_play_pause_single
        self._on_play_double = on_play_pause_double
        self._on_stop = on_stop
        self._on_next_tap = on_next_tap
        self._on_next_hold = on_next_hold
        self._on_prev_tap = on_prev_tap
        self._on_prev_hold = on_prev_hold
        self._is_active = is_active

        self._lock = threading.Lock()
        self._play_timer: threading.Timer | None = None
        self._hold_timers: dict[str, threading.Timer] = {}
        self._held_fired: set[str] = set()
        self._down_keys: set[str] = set()
        self._listener: keyboard.Listener | None = None

    def start(self) -> None:
        if self._listener is not None:
            return
        self._listener = keyboard.Listener(
            on_press=self._handle_press, on_release=self._handle_release
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        with self._lock:
            if self._play_timer:
                self._play_timer.cancel()
                self._play_timer = None
            for t in self._hold_timers.values():
                t.cancel()
            self._hold_timers.clear()
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _classify_key(self, key) -> str | None:
        vk = getattr(key, "vk", None)
        if key == keyboard.Key.media_play_pause or vk == 0xB3:
            return "play_pause"
        if key == getattr(keyboard.Key, "media_stop", None) or vk == 0xB2:
            return "stop"
        if key == keyboard.Key.media_next or vk == 0xB0:
            return "next"
        if key == keyboard.Key.media_previous or vk == 0xB1:
            return "prev"
        return None

    def _handle_press(self, key) -> None:
        try:
            kind = self._classify_key(key)
            if not kind or not self._is_active():
                return
            if kind == "play_pause":
                self._trigger_play_pause()
            elif kind == "stop":
                self._on_stop()
            elif kind in ("next", "prev"):
                self._start_hold(kind)
        except Exception:
            pass

    def _handle_release(self, key) -> None:
        try:
            kind = self._classify_key(key)
            if kind in ("next", "prev"):
                self._finish_hold(kind)
        except Exception:
            pass

    def _trigger_play_pause(self) -> None:
        with self._lock:
            if self._play_timer is not None:
                self._play_timer.cancel()
                self._play_timer = None
                fire_double = True
            else:
                fire_double = False
                t = threading.Timer(self.DOUBLE_PRESS_SEC, self._fire_single_play)
                t.daemon = True
                self._play_timer = t
                t.start()
        if fire_double:
            self._on_play_double()

    def _fire_single_play(self) -> None:
        with self._lock:
            self._play_timer = None
        self._on_play_single()

    def _start_hold(self, kind: str) -> None:
        with self._lock:
            if kind in self._down_keys:
                return  # ignore OS auto-repeat while held
            self._down_keys.add(kind)
            self._held_fired.discard(kind)
            t = threading.Timer(self.HOLD_SEC, self._fire_hold, args=(kind,))
            t.daemon = True
            self._hold_timers[kind] = t
            t.start()

    def _fire_hold(self, kind: str) -> None:
        with self._lock:
            self._hold_timers.pop(kind, None)
            if kind not in self._down_keys:
                return
            self._held_fired.add(kind)
        if kind == "next":
            self._on_next_hold()
        else:
            self._on_prev_hold()

    def _finish_hold(self, kind: str) -> None:
        with self._lock:
            self._down_keys.discard(kind)
            t = self._hold_timers.pop(kind, None)
            if t:
                t.cancel()
            was_held = kind in self._held_fired
            self._held_fired.discard(kind)
        if not was_held:
            if kind == "next":
                self._on_next_tap()
            else:
                self._on_prev_tap()
