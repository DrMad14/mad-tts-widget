"""Mad TTS Widget v1.1.0: Tabbed Settings, Hotkey Recorder, Auto-Language & Single-Instance."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import sys
import threading
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QFileSystemWatcher,
    QObject,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QGuiApplication,
    QScreen,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSlider,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from pynput import keyboard

from config_store import (
    APP_VERSION,
    BASE_DIR,
    DATA_DIR,
    DEFAULT_CONFIG,
    GITHUB_REPO,
    HISTORY_FILE,
    LATEST_FILE,
    SPEED_OPTIONS,
    VOICE_CATALOG,
    load_config,
    load_history,
    save_config,
)
from icons import app_tray_icon, svg_icon
from text_cleaner import clean_for_speech, make_preview
from tts_engine import (
    ExportMp3Thread,
    FetchVoicesThread,
    TTSEngine,
    load_cached_voices,
)
from ui_widgets import (
    HotkeyRecorder,
    MiniToast,
    PlayPauseButton,
    ScrubProgressBar,
    ToggleSwitch,
)
from win_utils import (
    GlobalHotkeyManager,
    MediaKeyListener,
    SingleInstanceGuard,
    fetch_latest_github_release,
    get_taskbar_band,
    is_antigravity_foreground,
    is_foreground_fullscreen,
    is_startup_enabled,
    notify_existing_instance,
    raise_above_taskbar,
    send_ctrl_c,
    set_startup_enabled,
)

LOG_FILE = BASE_DIR / "app.log"
EXE_FILE = BASE_DIR / "MadTTSWidget.exe"


def _fmt_speed(speed: float) -> str:
    if abs(speed - round(speed)) < 1e-6:
        return f"{speed:.1f}x"
    return f"{speed:.2f}".rstrip("0") + "x"


def _setup_logging() -> logging.Logger:
    logger = logging.getLogger("agy_tts")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = RotatingFileHandler(
            LOG_FILE, maxBytes=512 * 1024, backupCount=2, encoding="utf-8"
        )
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        handler.setFormatter(fmt)
        logger.addHandler(handler)

    def _excepthook(exc_type, exc_val, exc_tb) -> None:
        logger.critical("Uncaught exception", exc_info=(exc_type, exc_val, exc_tb))

    def _thread_excepthook(args) -> None:
        logger.critical(
            "Uncaught thread exception",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    return logger


QSS = """
QWidget#PillContainer {
    background-color: #14161A;
    border: 1px solid #2D3440;
    border-radius: 21px;
}
QWidget#DockedContainer {
    background-color: #14161A;
    border: 1px solid #2D3440;
    border-radius: 12px;
}
QDialog#SettingsDialog {
    background-color: #14161A;
}
QTabWidget::pane {
    border: 1px solid #262C36;
    border-radius: 10px;
    background-color: #16191F;
    padding: 4px;
}
QTabBar::tab {
    background-color: #14161A;
    color: #94A3B8;
    padding: 7px 16px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background-color: #1E222A;
    color: #F8FAFC;
    border-bottom: 2px solid #3B82F6;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    color: #E2E8F0;
    background-color: #1A1D24;
}
QLabel {
    color: #F1F5F9;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12px;
    background: transparent;
}
QLabel#SectionTitle {
    color: #F8FAFC;
    font-size: 13px;
    font-weight: 600;
}
QLabel#MutedLabel {
    color: #94A3B8;
    font-size: 11px;
}
QLabel#MonoValLabel {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    color: #CBD5E1;
}
QPushButton {
    background-color: #1E222A;
    color: #E2E8F0;
    border: 1px solid #2D3440;
    border-radius: 9px;
    padding: 5px 11px;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #282E38;
    border-color: #3E4859;
}
QPushButton:pressed {
    background-color: #181C23;
}
QPushButton:disabled {
    color: #64748B;
    background-color: #171A20;
    border-color: #232833;
}
QPushButton#HotkeyRecBtn {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    font-weight: 600;
    padding: 5px 10px;
    min-width: 175px;
    text-align: center;
}
QPushButton#HotkeyRecBtn[recording="true"] {
    background-color: #1E3A8A;
    border-color: #60A5FA;
    color: #FFFFFF;
}
QPushButton#ClearBtn {
    min-width: 28px;
    max-width: 28px;
    padding: 5px 0px;
    color: #94A3B8;
}
QPushButton#ClearBtn:hover {
    color: #F8FAFC;
}
QPushButton#FooterBtn {
    padding: 4px 10px;
    font-size: 11px;
    border-radius: 7px;
}
QPushButton#PillPrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    border-radius: 13px;
    min-width: 28px;
    max-width: 28px;
    min-height: 26px;
    max-height: 26px;
    padding: 0px;
}
QPushButton#PillPrimaryBtn:hover {
    background-color: #3B82F6;
    border-color: #60A5FA;
}
QPushButton#PillIconBtn {
    background-color: #1E222A;
    border: 1px solid #2D3440;
    border-radius: 13px;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
    padding: 0px;
}
QPushButton#PillIconBtn:hover {
    background-color: #282E38;
    border-color: #3E4859;
}
QPushButton#DockSpeedBtn {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 10px;
    font-weight: 600;
    background-color: #1E222A;
    color: #E2E8F0;
    border: 1px solid #2D3440;
    border-radius: 10px;
    padding: 2px 7px;
    min-height: 22px;
    max-height: 22px;
}
QPushButton#DockSpeedBtn:hover {
    background-color: #282E38;
    border-color: #3E4859;
}
QPushButton#SpeedSegBtn {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 8px;
    background-color: #1E222A;
    color: #CBD5E1;
    border: 1px solid #2D3440;
}
QPushButton#SpeedSegBtn:hover {
    background-color: #282E38;
}
QPushButton#SpeedSegBtn:checked {
    background-color: #2563EB;
    color: #FFFFFF;
    border-color: #3B82F6;
}
QComboBox {
    background-color: #1E222A;
    color: #F1F5F9;
    border: 1px solid #2D3440;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
}
QComboBox:hover {
    border-color: #3E4859;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #1A1E25;
    color: #F1F5F9;
    border: 1px solid #2D3440;
    selection-background-color: #2563EB;
}
QFrame#HDivider {
    background-color: #262C36;
    max-height: 1px;
    min-height: 1px;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #1E222A;
    border: 1px solid #2D3440;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #2563EB;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #F8FAFC;
    border: 2px solid #3B82F6;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #FFFFFF;
    border-color: #60A5FA;
}
QMenu {
    background-color: #14161A;
    color: #F1F5F9;
    border: 1px solid #2D3440;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 18px 6px 12px;
    border-radius: 6px;
}
QMenu::item:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: #262C36;
    margin: 4px 8px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: #14161A;
    width: 7px;
    margin: 2px 0;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #2D3440;
    min-height: 24px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #3E4859;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


class _UpdateCheckThread(QThread):
    result_ready = Signal(str, str, str)  # latest_tag, url, err

    def run(self) -> None:
        try:
            tag, url = fetch_latest_github_release(GITHUB_REPO)
            self.result_ready.emit(tag, url, "")
        except Exception as exc:
            self.result_ready.emit("", "", str(exc))


class _Bridge(QObject):
    speak_latest_requested = Signal()
    speak_selection_requested = Signal()
    speak_clipboard_requested = Signal()
    play_pause_requested = Signal()
    stop_requested = Signal()
    skip_next_requested = Signal()
    skip_prev_requested = Signal()
    reply_next_requested = Signal()
    reply_prev_requested = Signal()
    toggle_auto_speak_requested = Signal()
    history_changed = Signal()
    show_requested = Signal()
    new_reply_received = Signal(str, bool)


class SettingsWindow(QDialog):
    """Tabbed Graphite + Crisp Blue settings window (Audio | Widget | Hotkeys)."""

    def __init__(self, ctrl: "MadTTSController") -> None:
        super().__init__(None)
        self.ctrl = ctrl
        self.setObjectName("SettingsDialog")
        self.setWindowTitle(f"Mad TTS Widget — Settings (v{APP_VERSION})")
        self.setWindowIcon(app_tray_icon())
        self.setFixedWidth(495)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowCloseButtonHint
        )

        self._all_voices: list[dict[str, str]] = load_cached_voices()
        self._fetch_thread: FetchVoicesThread | None = None
        self._update_thread: _UpdateCheckThread | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self._build_audio_tab()
        self._build_widget_tab()
        self._build_hotkeys_tab()

        # Footer bar
        footer = QHBoxLayout()
        footer.setSpacing(6)
        ver_lbl = QLabel(f"v{APP_VERSION}")
        ver_lbl.setObjectName("MutedLabel")

        self.reset_pos_btn = QPushButton("Reset Position")
        self.reset_pos_btn.setObjectName("FooterBtn")
        self.reset_pos_btn.clicked.connect(self.ctrl.reset_position)

        self.open_log_btn = QPushButton("Open Log")
        self.open_log_btn.setObjectName("FooterBtn")
        self.open_log_btn.clicked.connect(self.ctrl.open_log_file)

        self.update_btn = QPushButton("Check Updates")
        self.update_btn.setObjectName("FooterBtn")
        self.update_btn.clicked.connect(self._on_check_updates)

        footer.addWidget(ver_lbl)
        footer.addStretch(1)
        footer.addWidget(self.reset_pos_btn)
        footer.addWidget(self.open_log_btn)
        footer.addWidget(self.update_btn)
        root.addLayout(footer)

        self.setStyleSheet(QSS)
        self.sync_from_config()

    def _build_audio_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Engine
        eng_row = QHBoxLayout()
        eng_row.setSpacing(8)
        eng_lbl = QLabel("Engine")
        eng_lbl.setObjectName("MutedLabel")
        eng_lbl.setFixedWidth(60)
        self.engine_combo = QComboBox()
        self.engine_combo.addItem("Edge Neural (Online, Free)", "edge-tts")
        self.engine_combo.addItem("Windows Built-in (100% Offline)", "windows-offline")
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        eng_row.addWidget(eng_lbl)
        eng_row.addWidget(self.engine_combo, 1)
        layout.addLayout(eng_row)

        # Language filter + Load All 300+
        lang_row = QHBoxLayout()
        lang_row.setSpacing(8)
        l_lbl = QLabel("Language")
        l_lbl.setObjectName("MutedLabel")
        l_lbl.setFixedWidth(60)
        self.lang_combo = QComboBox()
        self.lang_combo.currentIndexChanged.connect(self._populate_voices)
        self.load_voices_btn = QPushButton("Load All 300+")
        self.load_voices_btn.setToolTip("Download full Microsoft neural voice list")
        self.load_voices_btn.clicked.connect(self._on_load_all_voices)
        lang_row.addWidget(l_lbl)
        lang_row.addWidget(self.lang_combo, 1)
        lang_row.addWidget(self.load_voices_btn)
        layout.addLayout(lang_row)

        # Voice + Preview
        voice_row = QHBoxLayout()
        voice_row.setSpacing(8)
        v_lbl = QLabel("Voice")
        v_lbl.setObjectName("MutedLabel")
        v_lbl.setFixedWidth(60)
        self.voice_combo = QComboBox()
        self.voice_combo.currentIndexChanged.connect(self._on_voice_changed)
        self.preview_btn = QPushButton("Preview")
        self.preview_btn.clicked.connect(self._on_preview)
        voice_row.addWidget(v_lbl)
        voice_row.addWidget(self.voice_combo, 1)
        voice_row.addWidget(self.preview_btn)
        layout.addLayout(voice_row)

        # Output device
        dev_row = QHBoxLayout()
        dev_row.setSpacing(8)
        d_lbl = QLabel("Output")
        d_lbl.setObjectName("MutedLabel")
        d_lbl.setFixedWidth(60)
        self.device_combo = QComboBox()
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        dev_row.addWidget(d_lbl)
        dev_row.addWidget(self.device_combo, 1)
        layout.addLayout(dev_row)
        self.ctrl.tts.audio_devices_changed.connect(self._refresh_devices)

        # Speed segmented row
        spd_row = QHBoxLayout()
        spd_row.setSpacing(6)
        s_lbl = QLabel("Speed")
        s_lbl.setObjectName("MutedLabel")
        s_lbl.setFixedWidth(60)
        spd_row.addWidget(s_lbl)
        self.speed_buttons: dict[float, QPushButton] = {}
        for spd in SPEED_OPTIONS:
            btn = QPushButton(_fmt_speed(spd))
            btn.setObjectName("SpeedSegBtn")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c=False, s=spd: self.ctrl.set_speed_live(s))
            self.speed_buttons[spd] = btn
            spd_row.addWidget(btn)
        spd_row.addStretch(1)
        layout.addLayout(spd_row)

        # Volume slider
        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)
        vol_lbl = QLabel("Volume")
        vol_lbl.setObjectName("MutedLabel")
        vol_lbl.setFixedWidth(60)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setSingleStep(5)
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.volume_val_lbl = QLabel("100%")
        self.volume_val_lbl.setObjectName("MonoValLabel")
        self.volume_val_lbl.setFixedWidth(36)
        self.volume_val_lbl.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        vol_row.addWidget(vol_lbl)
        vol_row.addWidget(self.volume_slider, 1)
        vol_row.addWidget(self.volume_val_lbl)
        layout.addLayout(vol_row)

        div = QFrame()
        div.setObjectName("HDivider")
        layout.addWidget(div)

        self.auto_lang_toggle = self._add_toggle_row(
            layout,
            "Auto-detect language voice",
            "Automatically switches voice for Bangla, Hindi, Arabic, CJK, etc.",
            lambda c: self.ctrl.set_auto_detect_language(c),
        )
        layout.addStretch(1)
        self._populate_lang_filter()
        self._populate_voices()
        self.tabs.addTab(tab, "Audio")

    def _build_widget_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Hover opacity slider
        hop_row = QHBoxLayout()
        hop_row.setSpacing(8)
        h_lbl = QLabel("Hover Opacity")
        h_lbl.setObjectName("MutedLabel")
        h_lbl.setFixedWidth(84)
        self.hover_op_slider = QSlider(Qt.Orientation.Horizontal)
        self.hover_op_slider.setRange(30, 100)
        self.hover_op_slider.setSingleStep(5)
        self.hover_op_slider.valueChanged.connect(self._on_hover_opacity_changed)
        self.hover_op_val = QLabel("95%")
        self.hover_op_val.setObjectName("MonoValLabel")
        self.hover_op_val.setFixedWidth(36)
        self.hover_op_val.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        hop_row.addWidget(h_lbl)
        hop_row.addWidget(self.hover_op_slider, 1)
        hop_row.addWidget(self.hover_op_val)
        layout.addLayout(hop_row)

        # Idle opacity slider
        iop_row = QHBoxLayout()
        iop_row.setSpacing(8)
        i_lbl = QLabel("Idle Opacity")
        i_lbl.setObjectName("MutedLabel")
        i_lbl.setFixedWidth(84)
        self.idle_op_slider = QSlider(Qt.Orientation.Horizontal)
        self.idle_op_slider.setRange(5, 100)
        self.idle_op_slider.setSingleStep(5)
        self.idle_op_slider.valueChanged.connect(self._on_idle_opacity_changed)
        self.idle_op_val = QLabel("18%")
        self.idle_op_val.setObjectName("MonoValLabel")
        self.idle_op_val.setFixedWidth(36)
        self.idle_op_val.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        iop_row.addWidget(i_lbl)
        iop_row.addWidget(self.idle_op_slider, 1)
        iop_row.addWidget(self.idle_op_val)
        layout.addLayout(iop_row)

        div = QFrame()
        div.setObjectName("HDivider")
        layout.addWidget(div)

        self.dock_toggle = self._add_toggle_row(
            layout,
            "Dock to Taskbar",
            "Compact 36px bar with Speed & Fly-up Last 3 Replies",
            lambda c: self.ctrl.set_docked_mode(c),
        )
        self.all_mon_toggle = self._add_toggle_row(
            layout,
            "Show docked bar on all monitors",
            "Mirrors the docked bar onto every monitor's taskbar",
            lambda c: self.ctrl.set_dock_all_monitors(c),
        )
        self.fullscreen_toggle = self._add_toggle_row(
            layout,
            "Hide during fullscreen",
            "Automatically hides when watching fullscreen video or gaming",
            lambda c: self.ctrl.set_fullscreen_hide(c),
        )
        self.auto_speak_toggle = self._add_toggle_row(
            layout,
            "Auto-speak new replies",
            "Queues & reads each new Antigravity reply automatically",
            lambda c: self.ctrl.set_auto_speak(c),
        )
        self.media_keys_toggle = self._add_toggle_row(
            layout,
            "Keyboard media keys (context-aware)",
            "Active when Mad TTS is playing or Antigravity is in focus",
            lambda c: self.ctrl.set_media_keys_enabled(c),
        )
        self.lock_toggle = self._add_toggle_row(
            layout,
            "Lock widget position",
            "Pins position & monitor across restarts",
            lambda c: self.ctrl.set_position_locked(c),
        )
        self.startup_toggle = self._add_toggle_row(
            layout,
            "Launch silently when Windows starts",
            None,
            self._on_startup_toggled,
        )
        layout.addStretch(1)
        self.tabs.addTab(tab, "Widget")

    def _build_hotkeys_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        intro = QLabel("Click any shortcut, then press any key or combo (no Ctrl/Shift required).")
        intro.setObjectName("MutedLabel")
        layout.addWidget(intro)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_inner = QWidget()
        scroll_inner.setStyleSheet("background: transparent;")
        hk_layout = QVBoxLayout(scroll_inner)
        hk_layout.setContentsMargins(0, 2, 6, 2)
        hk_layout.setSpacing(7)

        self.hotkey_recorders: dict[str, HotkeyRecorder] = {}
        rows = [
            ("play_latest", "Play Latest Reply"),
            ("play_pause", "Play / Pause Toggle"),
            ("play_clipboard", "Play Clipboard"),
            ("play_selection", "Read Highlighted Text"),
            ("stop", "Stop Playback"),
            ("skip_next", "Skip Forward 1 Sentence"),
            ("skip_prev", "Skip Back 1 Sentence"),
            ("reply_prev", "Previous (Older) Reply"),
            ("reply_next", "Next (Newer) Reply"),
            ("toggle_auto_speak", "Toggle Auto-Speak Replies"),
        ]
        for key_name, label in rows:
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(label)
            rec = HotkeyRecorder("")
            rec.hotkey_changed.connect(
                lambda combo, k=key_name: self.ctrl.update_hotkey(k, combo)
            )
            rec.recording_changed.connect(
                lambda active: self.ctrl.set_hotkeys_paused(active)
            )
            clr = QPushButton("×")
            clr.setObjectName("ClearBtn")
            clr.setToolTip("Clear shortcut")
            clr.clicked.connect(lambda _c=False, k=key_name: self.ctrl.update_hotkey(k, ""))
            self.hotkey_recorders[key_name] = rec
            row.addWidget(lbl, 1)
            row.addWidget(rec)
            row.addWidget(clr)
            hk_layout.addLayout(row)

        hk_layout.addStretch(1)
        scroll.setWidget(scroll_inner)
        scroll.setFixedHeight(235)
        layout.addWidget(scroll)

        reset_row = QHBoxLayout()
        reset_row.addStretch(1)
        reset_hk_btn = QPushButton("Reset Default Hotkeys")
        reset_hk_btn.clicked.connect(self.ctrl.reset_default_hotkeys)
        reset_row.addWidget(reset_hk_btn)
        layout.addLayout(reset_row)

        div = QFrame()
        div.setObjectName("HDivider")
        layout.addWidget(div)

        media_info = QLabel(
            "Hardware Media Keys (when active or Antigravity focused):\n"
            "• Play/Pause: tap to Play/Pause · double-press to read highlighted text\n"
            "• Next / Prev: tap to skip ±1 sentence · press & hold to switch reply"
        )
        media_info.setObjectName("MutedLabel")
        media_info.setWordWrap(True)
        layout.addWidget(media_info)
        self.tabs.addTab(tab, "Hotkeys")

    def _add_toggle_row(
        self,
        parent_layout: QVBoxLayout,
        title: str,
        subtitle: str | None,
        slot,
    ) -> ToggleSwitch:
        row = QHBoxLayout()
        row.setSpacing(10)
        if subtitle:
            col = QVBoxLayout()
            col.setSpacing(1)
            t = QLabel(title)
            s = QLabel(subtitle)
            s.setObjectName("MutedLabel")
            col.addWidget(t)
            col.addWidget(s)
            row.addLayout(col, 1)
        else:
            row.addWidget(QLabel(title), 1)
        toggle = ToggleSwitch()
        toggle.toggled.connect(slot)
        row.addWidget(toggle)
        parent_layout.addLayout(row)
        return toggle

    def closeEvent(self, event) -> None:
        self.hide()
        self.ctrl.set_hotkeys_paused(False)
        self.ctrl.sync_all_opacities()
        event.accept()

    def reject(self) -> None:
        self.hide()
        self.ctrl.set_hotkeys_paused(False)
        self.ctrl.sync_all_opacities()

    def _populate_lang_filter(self) -> None:
        cur = self.lang_combo.currentData() if self.lang_combo.count() else "curated"
        self.lang_combo.blockSignals(True)
        self.lang_combo.clear()
        self.lang_combo.addItem("Curated (English + Bangla)", "curated")
        if self._all_voices:
            self.lang_combo.addItem(f"All Languages ({len(self._all_voices)})", "all")
            locales = sorted({v["locale"] for v in self._all_voices if v.get("locale")})
            for loc in locales:
                self.lang_combo.addItem(loc, loc)
        idx = self.lang_combo.findData(cur)
        self.lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.lang_combo.blockSignals(False)

    def _populate_voices(self) -> None:
        mode = self.lang_combo.currentData() or "curated"
        saved_voice = self.ctrl.config.get("voice", "en-US-AndrewNeural")
        self.voice_combo.blockSignals(True)
        self.voice_combo.clear()
        if mode == "curated" or not self._all_voices:
            for vid, label in VOICE_CATALOG:
                self.voice_combo.addItem(label, vid)
        elif mode == "all":
            for v in self._all_voices:
                self.voice_combo.addItem(v["label"], v["id"])
        else:
            for v in self._all_voices:
                if v.get("locale") == mode:
                    self.voice_combo.addItem(v["label"], v["id"])
        idx = self.voice_combo.findData(saved_voice)
        if idx < 0 and mode == "curated" and self._all_voices:
            # Saved voice is from full catalog — switch filter so it stays visible
            self.lang_combo.blockSignals(True)
            self.lang_combo.setCurrentIndex(1)
            self.lang_combo.blockSignals(False)
            for v in self._all_voices:
                self.voice_combo.addItem(v["label"], v["id"])
            idx = self.voice_combo.findData(saved_voice)
        if idx >= 0:
            self.voice_combo.setCurrentIndex(idx)
        self.voice_combo.blockSignals(False)

    def sync_from_config(self) -> None:
        cfg = self.ctrl.config
        idx_e = self.engine_combo.findData(cfg.get("engine", "edge-tts"))
        if idx_e >= 0:
            self.engine_combo.blockSignals(True)
            self.engine_combo.setCurrentIndex(idx_e)
            self.engine_combo.blockSignals(False)

        self._populate_voices()
        self._refresh_devices()

        cur_spd = float(cfg.get("speed", 1.25))
        for s, btn in self.speed_buttons.items():
            btn.setChecked(abs(s - cur_spd) < 1e-6)

        vol = int(cfg.get("volume", 100))
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(vol)
        self.volume_slider.blockSignals(False)
        self.volume_val_lbl.setText(f"{vol}%")

        hop = int(cfg.get("hover_opacity", 95))
        self.hover_op_slider.blockSignals(True)
        self.hover_op_slider.setValue(hop)
        self.hover_op_slider.blockSignals(False)
        self.hover_op_val.setText(f"{hop}%")

        iop = int(cfg.get("idle_opacity", 18))
        self.idle_op_slider.blockSignals(True)
        self.idle_op_slider.setValue(iop)
        self.idle_op_slider.blockSignals(False)
        self.idle_op_val.setText(f"{iop}%")

        pairs = [
            (self.auto_lang_toggle, bool(cfg.get("auto_detect_language", True))),
            (self.dock_toggle, bool(cfg.get("docked_mode", False))),
            (self.all_mon_toggle, bool(cfg.get("dock_all_monitors", True))),
            (self.fullscreen_toggle, bool(cfg.get("fullscreen_hide", True))),
            (self.auto_speak_toggle, bool(cfg.get("auto_speak", False))),
            (self.media_keys_toggle, bool(cfg.get("media_keys_enabled", True))),
            (self.lock_toggle, bool(cfg.get("position_locked", False))),
            (self.startup_toggle, is_startup_enabled()),
        ]
        for tog, val in pairs:
            tog.blockSignals(True)
            tog.setChecked(val)
            tog.blockSignals(False)

        self.all_mon_toggle.setEnabled(bool(cfg.get("docked_mode", False)))

        hk = cfg.get("hotkeys", {})
        for k, rec in self.hotkey_recorders.items():
            rec.set_combo(str(hk.get(k, "")))

    def _on_engine_changed(self) -> None:
        self.ctrl.config["engine"] = self.engine_combo.currentData()
        save_config(self.ctrl.config)

    def _on_voice_changed(self) -> None:
        vid = self.voice_combo.currentData()
        if vid:
            self.ctrl.config["voice"] = vid
            save_config(self.ctrl.config)

    def _on_load_all_voices(self) -> None:
        self.load_voices_btn.setEnabled(False)
        self.load_voices_btn.setText("Loading…")
        t = FetchVoicesThread(self)
        t.voices_loaded.connect(self._on_voices_loaded)
        t.failed.connect(self._on_voices_failed)
        self._fetch_thread = t
        t.start()

    def _on_voices_loaded(self, items: list[dict[str, str]]) -> None:
        self._all_voices = items
        self.load_voices_btn.setEnabled(True)
        self.load_voices_btn.setText(f"Loaded ({len(items)})")
        self._populate_lang_filter()
        idx_all = self.lang_combo.findData("all")
        if idx_all >= 0:
            self.lang_combo.setCurrentIndex(idx_all)
        self._populate_voices()

    def _on_voices_failed(self, err: str) -> None:
        self.load_voices_btn.setEnabled(True)
        self.load_voices_btn.setText("Load All 300+")
        self.ctrl.logger.warning("Failed to fetch full voice list: %s", err)

    def _refresh_devices(self) -> None:
        pref = self.ctrl.config.get("audio_device", "default")
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        for dev_id, label in TTSEngine.list_audio_devices():
            self.device_combo.addItem(label, dev_id)
        idx = self.device_combo.findData(pref)
        self.device_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.device_combo.blockSignals(False)

    def _on_device_changed(self) -> None:
        pref = self.device_combo.currentData() or "default"
        self.ctrl.set_audio_device(pref)

    def _on_preview(self) -> None:
        voice = self.voice_combo.currentData() or self.ctrl.config["voice"]
        self.ctrl.tts.preview_voice(
            voice, float(self.ctrl.config["speed"]), int(self.ctrl.config["volume"])
        )

    def _on_volume_changed(self, val: int) -> None:
        self.volume_val_lbl.setText(f"{val}%")
        self.ctrl.set_volume_live(val)

    def _on_hover_opacity_changed(self, val: int) -> None:
        self.hover_op_val.setText(f"{val}%")
        self.ctrl.set_hover_opacity(val)

    def _on_idle_opacity_changed(self, val: int) -> None:
        self.idle_op_val.setText(f"{val}%")
        self.ctrl.set_idle_opacity(val)

    def _on_startup_toggled(self, checked: bool) -> None:
        target = EXE_FILE if EXE_FILE.exists() else (BASE_DIR / "launch.vbs")
        ok = set_startup_enabled(checked, target)
        if not ok:
            self.ctrl.logger.warning("Startup registry toggle failed")
            self.startup_toggle.blockSignals(True)
            self.startup_toggle.setChecked(is_startup_enabled())
            self.startup_toggle.blockSignals(False)

    def _on_check_updates(self) -> None:
        self.update_btn.setEnabled(False)
        self.update_btn.setText("Checking…")
        t = _UpdateCheckThread(self)
        t.result_ready.connect(self._on_update_result)
        self._update_thread = t
        t.start()

    def _on_update_result(self, tag: str, url: str, err: str) -> None:
        self.update_btn.setEnabled(True)
        if err or not tag:
            self.update_btn.setText("Check Failed")
            return
        remote_clean = tag.lstrip("v")
        if remote_clean != APP_VERSION and tuple(
            int(x) for x in remote_clean.split(".") if x.isdigit()
        ) > tuple(int(x) for x in APP_VERSION.split(".") if x.isdigit()):
            self.update_btn.setText(f"Update {tag} ↗")
            if url:
                QDesktopServices.openUrl(QUrl(url))
        else:
            self.update_btn.setText("Up to date ✓")


class BarWidget(QWidget):
    """Renders either Floating Pill (~152x42) or Taskbar-Docked Bar (~215x36)."""

    def __init__(
        self,
        ctrl: "MadTTSController",
        docked: bool,
        target_screen: QScreen | None = None,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Mad TTS Widget")
        self.setWindowIcon(app_tray_icon())

        self.ctrl = ctrl
        self.docked = docked
        self.target_screen = target_screen
        self._drag_offset: QPoint | None = None
        self._hovered = False

        self._opacity_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._opacity_anim.setDuration(160)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._build_ui()
        self.refresh_state(ctrl.tts.state, ctrl.last_status)
        self.refresh_auto_speak_dot()
        self.refresh_lock_ui()
        self.setWindowOpacity(float(ctrl.config.get("idle_opacity", 18)) / 100.0)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.container = QWidget()
        self.container.setObjectName("DockedContainer" if self.docked else "PillContainer")
        outer.addWidget(self.container)

        row = QHBoxLayout(self.container)
        row.setContentsMargins(8 if self.docked else 10, 0, 8 if self.docked else 10, 0)
        row.setSpacing(6)

        if not self.docked:
            self.grip_label = QLabel()
            self.grip_label.setPixmap(svg_icon("grip", "#64748B", 13).pixmap(13, 13))
            row.addWidget(self.grip_label)
        else:
            self.grip_label = None

        self.status_dot = QLabel()
        self.status_dot.setFixedSize(9, 9)
        row.addWidget(self.status_dot)

        self.play_btn = PlayPauseButton()
        self.play_btn.setObjectName("PillPrimaryBtn")
        self.play_btn.setIcon(svg_icon("play", "#FFFFFF", 13))
        self.play_btn.setToolTip("Click: Play/Pause · Double-click: Play Latest fresh")
        self.play_btn.single_clicked.connect(self.ctrl.play_or_toggle_pause)
        self.play_btn.double_clicked.connect(self.ctrl.play_latest)
        row.addWidget(self.play_btn)

        self.stop_btn = QPushButton()
        self.stop_btn.setObjectName("PillIconBtn")
        self.stop_btn.setIcon(svg_icon("stop", "#E2E8F0", 12))
        self.stop_btn.setToolTip("Stop playback")
        self.stop_btn.clicked.connect(self.ctrl.stop_all)
        row.addWidget(self.stop_btn)

        self.clip_btn = QPushButton()
        self.clip_btn.setObjectName("PillIconBtn")
        self.clip_btn.setIcon(svg_icon("clipboard", "#E2E8F0", 13))
        self.clip_btn.setToolTip("Read Windows clipboard aloud")
        self.clip_btn.clicked.connect(self.ctrl.play_clipboard)
        row.addWidget(self.clip_btn)

        if self.docked:
            self.speed_btn = QPushButton(_fmt_speed(float(self.ctrl.config["speed"])))
            self.speed_btn.setObjectName("DockSpeedBtn")
            self.speed_btn.setToolTip("Click to cycle speed live")
            self.speed_btn.clicked.connect(self.ctrl.cycle_speed)
            row.addWidget(self.speed_btn)

            self.history_btn = QPushButton()
            self.history_btn.setObjectName("PillIconBtn")
            self.history_btn.setIcon(svg_icon("chevron_up", "#E2E8F0", 13))
            self.history_btn.setToolTip("Last 3 Antigravity replies")
            self.history_btn.clicked.connect(self._show_flyup_history)
            row.addWidget(self.history_btn)
        else:
            self.speed_btn = None
            self.history_btn = None

        self.progress_bar = ScrubProgressBar(self.container)
        self.progress_bar.seek_requested.connect(self.ctrl.tts.seek_to_ratio)

        self.setStyleSheet(QSS)
        self.adjustSize()
        self.setFixedHeight(36 if self.docked else 42)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "progress_bar") and hasattr(self, "container"):
            cw = self.container.width()
            ch = self.container.height()
            pad = 10 if self.docked else 14
            self.progress_bar.setGeometry(pad, ch - 10, max(10, cw - 2 * pad), 10)
            self.progress_bar.raise_()

    def refresh_state(self, state: str, status_msg: str) -> None:
        self._state = state
        self.status_dot.setToolTip(status_msg)
        self.refresh_auto_speak_dot()
        if state == "idle":
            self.play_btn.setIcon(svg_icon("play", "#FFFFFF", 13))
            self.stop_btn.setEnabled(False)
        elif state == "loading":
            self.play_btn.setIcon(svg_icon("pause", "#FFFFFF", 13))
            self.stop_btn.setEnabled(True)
        elif state == "playing":
            self.play_btn.setIcon(svg_icon("pause", "#FFFFFF", 13))
            self.stop_btn.setEnabled(True)
        elif state == "paused":
            self.play_btn.setIcon(svg_icon("play", "#FFFFFF", 13))
            self.stop_btn.setEnabled(True)

    def refresh_auto_speak_dot(self) -> None:
        state = getattr(self, "_state", "idle")
        color = {
            "idle": "#64748B",
            "loading": "#60A5FA",
            "playing": "#22C55E",
            "paused": "#F59E0B",
        }.get(state, "#64748B")
        auto_on = bool(self.ctrl.config.get("auto_speak", False))
        border = "1.5px solid #3B82F6" if auto_on else "none"
        self.status_dot.setStyleSheet(
            f"background-color: {color}; border-radius: 4px; border: {border};"
        )

    def refresh_speed(self, speed: float) -> None:
        if self.speed_btn is not None:
            self.speed_btn.setText(_fmt_speed(speed))

    def refresh_progress(self, ratio: float, active: bool) -> None:
        self.progress_bar.set_progress(ratio, active)

    def refresh_lock_ui(self) -> None:
        locked = bool(self.ctrl.config.get("position_locked", False))
        if self.grip_label is not None:
            color = "#334155" if locked else "#64748B"
            self.grip_label.setPixmap(svg_icon("grip", color, 13).pixmap(13, 13))
            self.grip_label.setToolTip(
                "Position locked" if locked else "Drag to move · Right-click for menu"
            )

    @staticmethod
    def _calc_flyup_pos(btn_top_left: QPoint, menu_size: QSize, scr_geo: QRect) -> QPoint:
        pop_y = max(scr_geo.top() + 8, btn_top_left.y() - menu_size.height() - 6)
        pop_x = max(
            scr_geo.left() + 8,
            min(btn_top_left.x(), scr_geo.right() - menu_size.width() - 8),
        )
        return QPoint(pop_x, pop_y)

    def _show_flyup_history(self) -> None:
        if not self.history_btn:
            return
        self.ctrl.reload_history()
        menu = QMenu(self)
        menu.setStyleSheet(QSS)
        items = self.ctrl.history[:3]
        if not items:
            empty = menu.addAction("No replies captured yet")
            empty.setEnabled(False)
        else:
            for entry in items:
                snippet = make_preview(entry.get("text", ""), 38)
                ts = entry.get("timestamp", "")[-8:]
                act = menu.addAction(f"{ts}  {snippet}")
                act.triggered.connect(
                    lambda _c=False, t=entry.get("text", ""): self.ctrl.speak_text(t)
                )
        menu.adjustSize()
        btn_top_left = self.history_btn.mapToGlobal(QPoint(0, 0))
        scr = (
            self.target_screen
            or QGuiApplication.screenAt(btn_top_left)
            or QGuiApplication.primaryScreen()
        )
        scr_geo = scr.geometry() if scr else QRect(0, 0, 1920, 1080)
        menu.exec(self._calc_flyup_pos(btn_top_left, menu.sizeHint(), scr_geo))

    def animate_opacity(self, target: float) -> None:
        self._opacity_anim.stop()
        self._opacity_anim.setStartValue(self.windowOpacity())
        self._opacity_anim.setEndValue(target)
        self._opacity_anim.start()

    def set_immediate_opacity(self, target: float) -> None:
        self._opacity_anim.stop()
        self.setWindowOpacity(target)

    def sync_opacity(self) -> None:
        key = "hover_opacity" if self._hovered else "idle_opacity"
        default = 95 if self._hovered else 18
        self.animate_opacity(float(self.ctrl.config.get(key, default)) / 100.0)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.animate_opacity(float(self.ctrl.config.get("hover_opacity", 95)) / 100.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if self._drag_offset is None:
            self.animate_opacity(float(self.ctrl.config.get("idle_opacity", 18)) / 100.0)
        super().leaveEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y() or event.angleDelta().x()
        if delta > 0:
            self.ctrl.tts.skip_next()
        elif delta < 0:
            self.ctrl.tts.skip_prev()
        event.accept()

    def contextMenuEvent(self, event) -> None:
        self.ctrl.show_context_menu(event.globalPos(), self)

    def mousePressEvent(self, event) -> None:
        if self.ctrl.config.get("position_locked", False):
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self.ctrl.config.get("position_locked", False):
            return
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            if self.docked and self.target_screen:
                bx, by, bw, bh = get_taskbar_band(self.target_screen)
                cy = by + max(0, (bh - self.height()) // 2)
                cx = max(bx + 8, min(new_pos.x(), bx + bw - self.width() - 8))
                self.move(cx, cy)
            else:
                self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            if self.docked and self.target_screen:
                bx, _, _, _ = get_taskbar_band(self.target_screen)
                self.ctrl.save_dock_offset(self.x() - bx)
            else:
                self.ctrl.save_floating_position(self)
            event.accept()


class MadTTSController(QObject):
    """Owns TTSEngine, synced BarWidgets, SettingsWindow, Tray, HTTP & Media Keys."""

    def __init__(
        self,
        logger: logging.Logger,
        headless_test: bool = False,
        guard: SingleInstanceGuard | None = None,
    ) -> None:
        super().__init__()
        self.logger = logger
        self._guard = guard
        self.config: dict[str, Any] = load_config()
        self.history: list[dict[str, Any]] = load_history()
        self._current_history_idx = 0
        self._last_spoken_text = ""
        self._export_thread: ExportMp3Thread | None = None
        self.last_status = "Ready"
        self._reply_queue: deque[str] = deque()
        self._bars: list[BarWidget] = []
        self._hidden_by_user = False
        self._hidden_by_fullscreen = False
        self._hotkey_mgr = GlobalHotkeyManager()

        self.bridge = _Bridge()
        self.tts = TTSEngine(self)
        self.tts.set_audio_device(self.config.get("audio_device", "default"))
        self.toast = MiniToast()
        self.settings_win = SettingsWindow(self)

        self._wire_signals()
        self.rebuild_bars()

        if not headless_test:
            self._setup_tray()
            self._start_watcher()
            self._start_http_server()
            self._hotkey_mgr.start()
            self.reload_hotkeys()
            self._start_media_keys()
            self._start_fullscreen_timer()
            self._start_zorder_timer()

    def _wire_signals(self) -> None:
        self.tts.state_changed.connect(self._on_tts_state)
        self.tts.status_changed.connect(self._on_status_changed)
        self.tts.progress_changed.connect(self._on_progress_changed)
        self.tts.playback_completed.connect(self._on_playback_completed)

        self.bridge.speak_latest_requested.connect(self.play_latest_with_toast)
        self.bridge.speak_selection_requested.connect(self.play_selection_or_latest)
        self.bridge.speak_clipboard_requested.connect(self.play_clipboard)
        self.bridge.play_pause_requested.connect(self.play_or_toggle_pause)
        self.bridge.stop_requested.connect(self.stop_all)
        self.bridge.skip_next_requested.connect(self._skip_next_with_toast)
        self.bridge.skip_prev_requested.connect(self._skip_prev_with_toast)
        self.bridge.reply_next_requested.connect(lambda: self.switch_reply(-1))
        self.bridge.reply_prev_requested.connect(lambda: self.switch_reply(1))
        self.bridge.toggle_auto_speak_requested.connect(self.toggle_auto_speak)
        self.bridge.history_changed.connect(self.reload_history)
        self.bridge.show_requested.connect(self._show_from_existing_signal)
        self.bridge.new_reply_received.connect(self._on_new_reply)

    def _on_tts_state(self, state: str) -> None:
        active = state in ("loading", "playing", "paused")
        for bar in self._bars:
            bar.refresh_state(state, self.last_status)
            if not active:
                bar.refresh_progress(0.0, False)

    def _on_status_changed(self, msg: str) -> None:
        self.last_status = msg
        for bar in self._bars:
            bar.status_dot.setToolTip(msg)

    def _on_progress_changed(self, ratio: float, _cur: int, _tot: int) -> None:
        active = self.tts.state in ("loading", "playing", "paused")
        for bar in self._bars:
            bar.refresh_progress(ratio, active)

    # --- Bar management ---

    def rebuild_bars(self) -> None:
        for bar in self._bars:
            bar.hide()
            bar.deleteLater()
        self._bars.clear()

        docked = bool(self.config.get("docked_mode", False))
        screens = QGuiApplication.screens() or [QGuiApplication.primaryScreen()]

        if docked:
            all_mon = bool(self.config.get("dock_all_monitors", True))
            target_screens = screens if all_mon else [self._pick_saved_screen(screens)]
            for scr in target_screens:
                if not scr:
                    continue
                bar = BarWidget(self, docked=True, target_screen=scr)
                self._position_docked_bar(bar, scr)
                if not self._hidden_by_user and not self._hidden_by_fullscreen:
                    bar.show()
                    raise_above_taskbar(int(bar.winId()), force=True)
                self._bars.append(bar)
        else:
            bar = BarWidget(self, docked=False)
            self._position_floating_bar(bar, screens)
            if not self._hidden_by_user and not self._hidden_by_fullscreen:
                bar.show()
            self._bars.append(bar)

    def _pick_saved_screen(self, screens: list[QScreen]) -> QScreen:
        mon = self.config.get("monitor_name")
        if mon:
            for s in screens:
                if s.name() == mon:
                    return s
        return QGuiApplication.primaryScreen() or screens[0]

    def _position_docked_bar(self, bar: BarWidget, screen: QScreen) -> None:
        bx, by, bw, bh = get_taskbar_band(screen)
        y = by + max(0, (bh - bar.height()) // 2)
        offset_x = self.config.get("dock_offset_x")
        if isinstance(offset_x, int):
            x = max(bx + 8, min(bx + offset_x, bx + bw - bar.width() - 8))
        else:
            x = max(bx + 8, bx + bw - bar.width() - 280)
        bar.move(x, y)

    def _position_floating_bar(self, bar: BarWidget, screens: list[QScreen]) -> None:
        x = self.config.get("window_x")
        y = self.config.get("window_y")
        target_screen = None
        mon = self.config.get("monitor_name")
        if mon:
            for s in screens:
                if s.name() == mon:
                    target_screen = s
                    break
        if target_screen is None and isinstance(x, int) and isinstance(y, int):
            target_screen = QGuiApplication.screenAt(QPoint(x + 20, y + 20))
        if target_screen is None:
            target_screen = QGuiApplication.primaryScreen() or screens[0]

        avail = target_screen.availableGeometry()
        if isinstance(x, int) and isinstance(y, int):
            cx = max(avail.left(), min(x, avail.right() - bar.width()))
            cy = max(avail.top(), min(y, avail.bottom() - bar.height()))
            bar.move(cx, cy)
        else:
            bar.move(avail.right() - bar.width() - 28, avail.top() + 24)

    def save_floating_position(self, bar: BarWidget) -> None:
        pos = bar.pos()
        scr = QGuiApplication.screenAt(bar.frameGeometry().center())
        self.config["window_x"] = pos.x()
        self.config["window_y"] = pos.y()
        self.config["monitor_name"] = scr.name() if scr else None
        save_config(self.config)

    def save_dock_offset(self, offset_x: int) -> None:
        self.config["dock_offset_x"] = int(offset_x)
        save_config(self.config)
        for bar in self._bars:
            if bar.docked and bar.target_screen:
                self._position_docked_bar(bar, bar.target_screen)

    def reset_position(self) -> None:
        self.config["window_x"] = None
        self.config["window_y"] = None
        self.config["dock_offset_x"] = None
        self.config["monitor_name"] = None
        self.config["position_locked"] = False
        save_config(self.config)
        self.settings_win.sync_from_config()
        self.rebuild_bars()
        self._show_toast("Position reset to primary monitor")

    def open_log_file(self) -> None:
        if not LOG_FILE.exists():
            LOG_FILE.write_text("", encoding="utf-8")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_FILE)))

    # --- Playback & Queue ---

    def reload_history(self) -> None:
        self.history = load_history()

    def _speak_opts(self, text: str) -> None:
        self.tts.speak(
            text,
            self.config["engine"],
            self.config["voice"],
            float(self.config["speed"]),
            int(self.config.get("volume", 100)),
            bool(self.config.get("auto_detect_language", True)),
        )

    def speak_text(self, text: str) -> None:
        self._reply_queue.clear()
        if not text.strip():
            return
        self._last_spoken_text = text
        self._speak_opts(text)

    def play_or_toggle_pause(self) -> None:
        if self.tts.state in ("playing", "paused"):
            self.tts.toggle_pause()
        else:
            self.play_latest()

    def play_latest(self) -> None:
        self._reply_queue.clear()
        self.reload_history()
        self._current_history_idx = 0
        text = ""
        if self.history:
            text = self.history[0].get("text", "")
        elif LATEST_FILE.exists():
            text = LATEST_FILE.read_text(encoding="utf-8", errors="replace").strip()

        if not text:
            self._on_status_changed("No Antigravity reply saved yet")
            return
        self._last_spoken_text = text
        self._speak_opts(text)

    def play_latest_with_toast(self) -> None:
        self.play_latest()
        if self.history:
            self._show_toast(f'Latest · "{make_preview(self.history[0].get("text", ""), 34)}"')

    def play_selection_or_latest(self) -> None:
        cb = QApplication.clipboard()
        if not cb:
            self.play_latest_with_toast()
            return
        old_text = cb.text()
        cb.setText("")
        send_ctrl_c()
        QTimer.singleShot(95, lambda: self._finish_selection_play(old_text))

    def _finish_selection_play(self, old_text: str) -> None:
        cb = QApplication.clipboard()
        new_text = cb.text() if cb else ""
        if cb is not None and old_text:
            cb.setText(old_text)
        cleaned = clean_for_speech(new_text)
        if cleaned:
            self.speak_text(cleaned)
            self._show_toast(f'Selection · "{make_preview(cleaned, 34)}"')
        else:
            self.play_latest_with_toast()

    def export_audio_mp3(self) -> None:
        text = self._last_spoken_text.strip()
        if not text:
            self.reload_history()
            if self.history:
                text = self.history[0].get("text", "")
        if not text:
            cb = QApplication.clipboard()
            text = clean_for_speech(cb.text() if cb else "")
        if not text:
            self._show_toast("Nothing to export yet")
            return

        exports_dir = BASE_DIR / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        default_name = f"mad_tts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"
        out_str, _ = QFileDialog.getSaveFileName(
            None,
            "Save Audio as MP3",
            str(exports_dir / default_name),
            "MP3 Audio (*.mp3)",
        )
        if not out_str:
            return
        out_path = Path(out_str)
        self._show_toast("Exporting MP3…", 3000)
        t = ExportMp3Thread(
            text,
            self.config["voice"],
            float(self.config["speed"]),
            out_path,
            bool(self.config.get("auto_detect_language", True)),
        )
        t.finished_ok.connect(lambda p: self._show_toast(f"Saved {Path(p).name} ✓"))
        t.failed.connect(lambda err: self._show_toast(f"Export failed: {err[:36]}", 2500))
        self._export_thread = t
        t.start()

    def switch_reply(self, delta: int) -> None:
        self.reload_history()
        if not self.history:
            self._show_toast("No saved replies yet")
            return
        new_idx = max(0, min(len(self.history) - 1, self._current_history_idx + delta))
        self._current_history_idx = new_idx
        entry = self.history[new_idx]
        text = entry.get("text", "")
        if text:
            self.speak_text(text)
            snippet = make_preview(text, 32)
            self._show_toast(f'Reply {new_idx + 1}/{len(self.history)} · "{snippet}"')

    def _skip_next_with_toast(self) -> None:
        self.tts.skip_next()
        if self.tts._chunks and self.tts.state != "idle":
            self._show_toast(f"Sentence {self.tts._current_idx + 1}/{len(self.tts._chunks)}")

    def _skip_prev_with_toast(self) -> None:
        self.tts.skip_prev()
        if self.tts._chunks and self.tts.state != "idle":
            self._show_toast(f"Sentence {self.tts._current_idx + 1}/{len(self.tts._chunks)}")

    def _show_toast(self, msg: str, duration_ms: int = 1500) -> None:
        anchor = next((b for b in self._bars if b.isVisible()), None)
        self.toast.show_message(msg, anchor, duration_ms)

    def play_clipboard(self) -> None:
        self._reply_queue.clear()
        cb = QApplication.clipboard()
        raw = cb.text() if cb else ""
        cleaned = clean_for_speech(raw)
        if not cleaned:
            self._on_status_changed("Clipboard has no readable text")
            return
        self._last_spoken_text = cleaned
        self._speak_opts(cleaned)

    def stop_all(self) -> None:
        self._reply_queue.clear()
        self.tts.stop()

    def _on_new_reply(self, text: str, force: bool) -> None:
        self.reload_history()
        text = text.strip()
        if not text:
            return
        if not force and not bool(self.config.get("auto_speak", False)):
            return

        if self.tts.state in ("loading", "playing", "paused"):
            if not self._reply_queue or self._reply_queue[-1] != text:
                self._reply_queue.append(text)
            self._on_status_changed(f"Speaking ({len(self._reply_queue)} queued)")
        else:
            self._last_spoken_text = text
            self._speak_opts(text)

    def _on_playback_completed(self) -> None:
        if self._reply_queue:
            next_text = self._reply_queue.popleft()
            self._last_spoken_text = next_text
            self._speak_opts(next_text)

    # --- Settings setters & Live Hotkey Rebinding ---

    def cycle_speed(self) -> None:
        cur = float(self.config.get("speed", 1.25))
        idx = SPEED_OPTIONS.index(cur) if cur in SPEED_OPTIONS else 0
        nxt = SPEED_OPTIONS[(idx + 1) % len(SPEED_OPTIONS)]
        self.set_speed_live(nxt)

    def set_speed_live(self, speed: float) -> None:
        self.config["speed"] = speed
        save_config(self.config)
        self.tts.set_speed(speed)
        for bar in self._bars:
            bar.refresh_speed(speed)
        if hasattr(self, "_tray_speed_actions"):
            for s, act in self._tray_speed_actions.items():
                act.setChecked(abs(s - speed) < 1e-6)
        self.settings_win.sync_from_config()

    def set_volume_live(self, pct: int) -> None:
        self.config["volume"] = max(0, min(100, int(pct)))
        save_config(self.config)
        self.tts.set_volume(self.config["volume"])

    def set_audio_device(self, pref: str) -> None:
        self.config["audio_device"] = pref or "default"
        save_config(self.config)
        self.tts.set_audio_device(self.config["audio_device"])

    def set_auto_detect_language(self, enabled: bool) -> None:
        self.config["auto_detect_language"] = bool(enabled)
        save_config(self.config)
        self.settings_win.sync_from_config()

    def set_hover_opacity(self, pct: int) -> None:
        self.config["hover_opacity"] = max(30, min(100, int(pct)))
        save_config(self.config)
        for bar in self._bars:
            bar.set_immediate_opacity(self.config["hover_opacity"] / 100.0)

    def set_idle_opacity(self, pct: int) -> None:
        self.config["idle_opacity"] = max(5, min(100, int(pct)))
        save_config(self.config)
        for bar in self._bars:
            if not bar._hovered:
                bar.set_immediate_opacity(self.config["idle_opacity"] / 100.0)

    def sync_all_opacities(self) -> None:
        for bar in self._bars:
            bar.sync_opacity()

    def set_auto_speak(self, enabled: bool) -> None:
        self.config["auto_speak"] = bool(enabled)
        save_config(self.config)
        for bar in self._bars:
            bar.refresh_auto_speak_dot()
        if hasattr(self, "_tray_auto_speak_action"):
            self._tray_auto_speak_action.setChecked(bool(enabled))
        self.settings_win.sync_from_config()

    def toggle_auto_speak(self) -> None:
        new_val = not bool(self.config.get("auto_speak", False))
        self.set_auto_speak(new_val)
        self._show_toast("Auto-Speak ON" if new_val else "Auto-Speak OFF")

    def set_position_locked(self, locked: bool) -> None:
        self.config["position_locked"] = bool(locked)
        save_config(self.config)
        for bar in self._bars:
            bar.refresh_lock_ui()
        self.settings_win.sync_from_config()

    def set_docked_mode(self, docked: bool) -> None:
        self.config["docked_mode"] = bool(docked)
        save_config(self.config)
        if hasattr(self, "_tray_dock_action"):
            self._tray_dock_action.setChecked(bool(docked))
        self.settings_win.sync_from_config()
        self.rebuild_bars()

    def set_dock_all_monitors(self, all_mon: bool) -> None:
        self.config["dock_all_monitors"] = bool(all_mon)
        save_config(self.config)
        self.settings_win.sync_from_config()
        if self.config.get("docked_mode", False):
            self.rebuild_bars()

    def set_fullscreen_hide(self, enabled: bool) -> None:
        self.config["fullscreen_hide"] = bool(enabled)
        save_config(self.config)
        if not enabled and self._hidden_by_fullscreen:
            self._hidden_by_fullscreen = False
            self._apply_visibility()
        self.settings_win.sync_from_config()

    def set_media_keys_enabled(self, enabled: bool) -> None:
        self.config["media_keys_enabled"] = bool(enabled)
        save_config(self.config)
        self.settings_win.sync_from_config()

    def update_hotkey(self, key_name: str, combo: str) -> None:
        self.config.setdefault("hotkeys", {})[key_name] = combo
        save_config(self.config)
        self.settings_win.sync_from_config()
        self.reload_hotkeys()

    def reset_default_hotkeys(self) -> None:
        self.config["hotkeys"] = dict(DEFAULT_CONFIG["hotkeys"])
        save_config(self.config)
        self.settings_win.sync_from_config()
        self.reload_hotkeys()

    def set_hotkeys_paused(self, paused: bool) -> None:
        self._hotkey_mgr.set_paused(paused)

    def _stop_hotkeys(self) -> None:
        self._hotkey_mgr.stop()

    def reload_hotkeys(self) -> None:
        hk = self.config.get("hotkeys", {})
        action_map = {
            "play_latest": self.bridge.speak_latest_requested.emit,
            "play_pause": self.bridge.play_pause_requested.emit,
            "play_clipboard": self.bridge.speak_clipboard_requested.emit,
            "play_selection": self.bridge.speak_selection_requested.emit,
            "stop": self.bridge.stop_requested.emit,
            "skip_next": self.bridge.skip_next_requested.emit,
            "skip_prev": self.bridge.skip_prev_requested.emit,
            "reply_prev": self.bridge.reply_prev_requested.emit,
            "reply_next": self.bridge.reply_next_requested.emit,
            "toggle_auto_speak": self.bridge.toggle_auto_speak_requested.emit,
        }
        mapping = {}
        for key_name, cb in action_map.items():
            combo = str(hk.get(key_name, "")).strip()
            if combo:
                mapping[combo] = cb
        self._hotkey_mgr.set_bindings(mapping)

    # --- Menus & Windows ---

    def _populate_recent_menu(self, menu: QMenu) -> None:
        self.reload_history()
        recent_sub = menu.addMenu("Recent Replies")
        items = self.history[:3]
        if not items:
            empty = recent_sub.addAction("No replies captured yet")
            empty.setEnabled(False)
            return
        for entry in items:
            snippet = make_preview(entry.get("text", ""), 36)
            ts = entry.get("timestamp", "")[-8:]
            act = recent_sub.addAction(f"{ts}  {snippet}")
            act.triggered.connect(
                lambda _c=False, t=entry.get("text", ""): self.speak_text(t)
            )

    def show_context_menu(self, global_pos: QPoint, source_bar: BarWidget) -> None:
        menu = QMenu(source_bar)
        menu.setStyleSheet(QSS)
        self._populate_recent_menu(menu)
        menu.addSeparator()

        a_auto = menu.addAction("Auto-Speak Replies")
        a_auto.setCheckable(True)
        a_auto.setChecked(bool(self.config.get("auto_speak", False)))

        a_dock = menu.addAction("Dock to Taskbar")
        a_dock.setCheckable(True)
        a_dock.setChecked(bool(self.config.get("docked_mode", False)))

        a_lock = menu.addAction("Lock Position")
        a_lock.setCheckable(True)
        a_lock.setChecked(bool(self.config.get("position_locked", False)))

        menu.addSeparator()
        a_export = menu.addAction("Save Audio as MP3…")
        a_settings = menu.addAction("Settings…")
        a_tray = menu.addAction("Minimize to Tray")
        menu.addSeparator()
        a_quit = menu.addAction("Quit")

        chosen = menu.exec(global_pos)
        if chosen == a_auto:
            self.set_auto_speak(not bool(self.config.get("auto_speak", False)))
        elif chosen == a_dock:
            self.set_docked_mode(not bool(self.config.get("docked_mode", False)))
        elif chosen == a_lock:
            self.set_position_locked(not bool(self.config.get("position_locked", False)))
        elif chosen == a_export:
            self.export_audio_mp3()
        elif chosen == a_settings:
            self.open_settings(source_bar)
        elif chosen == a_tray:
            self._hidden_by_user = True
            self._apply_visibility()
        elif chosen == a_quit:
            self.quit_app()

    def open_settings(self, source_bar: BarWidget | None = None) -> None:
        self.settings_win.sync_from_config()
        self.settings_win.adjustSize()
        ref = source_bar or (self._bars[0] if self._bars else None)
        screen = (
            QGuiApplication.screenAt(ref.frameGeometry().center())
            if ref
            else None
        ) or QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            geo = self.settings_win.frameGeometry()
            geo.moveCenter(avail.center())
            self.settings_win.move(geo.topLeft())
        self.settings_win.show()
        self.settings_win.raise_()
        self.settings_win.activateWindow()

    def _show_from_existing_signal(self) -> None:
        self._hidden_by_user = False
        self._apply_visibility()
        self._show_toast("Mad TTS Widget is already running")

    def _apply_visibility(self) -> None:
        should_show = not self._hidden_by_user and not self._hidden_by_fullscreen
        for bar in self._bars:
            if should_show:
                bar.show()
                bar.raise_()
            else:
                bar.hide()

    # --- Tray, Watcher, HTTP, Media Keys, Fullscreen, Z-order ---

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_tray_icon(), self)
        self.tray.setToolTip(
            "Mad TTS Widget · Click: Play/Pause Latest · Double-click: Show Widget"
        )
        self._tray_click_timer = QTimer(self)
        self._tray_click_timer.setSingleShot(True)
        self._tray_click_timer.setInterval(240)
        self._tray_click_timer.timeout.connect(self.play_or_toggle_pause)

        menu = QMenu()
        menu.setStyleSheet(QSS)
        a_play = QAction("Play / Pause Latest", self)
        a_play.triggered.connect(self.play_or_toggle_pause)
        a_clip = QAction("Play Clipboard", self)
        a_clip.triggered.connect(self.play_clipboard)
        a_stop = QAction("Stop Playback", self)
        a_stop.triggered.connect(self.stop_all)

        menu.addActions([a_play, a_clip, a_stop])
        self._populate_recent_menu(menu)
        menu.addSeparator()

        self._tray_auto_speak_action = QAction("Auto-Speak Replies", self)
        self._tray_auto_speak_action.setCheckable(True)
        self._tray_auto_speak_action.setChecked(bool(self.config.get("auto_speak", False)))
        self._tray_auto_speak_action.triggered.connect(self.set_auto_speak)
        menu.addAction(self._tray_auto_speak_action)

        self._tray_dock_action = QAction("Dock to Taskbar", self)
        self._tray_dock_action.setCheckable(True)
        self._tray_dock_action.setChecked(bool(self.config.get("docked_mode", False)))
        self._tray_dock_action.triggered.connect(self.set_docked_mode)
        menu.addAction(self._tray_dock_action)

        speed_menu = menu.addMenu("Speed")
        speed_group = QActionGroup(self)
        speed_group.setExclusive(True)
        self._tray_speed_actions: dict[float, QAction] = {}
        cur_spd = float(self.config.get("speed", 1.25))
        for spd in SPEED_OPTIONS:
            act = QAction(_fmt_speed(spd), self)
            act.setCheckable(True)
            act.setChecked(abs(spd - cur_spd) < 1e-6)
            act.triggered.connect(lambda _c=False, s=spd: self.set_speed_live(s))
            speed_group.addAction(act)
            speed_menu.addAction(act)
            self._tray_speed_actions[spd] = act

        menu.addSeparator()
        a_export = QAction("Save Audio as MP3…", self)
        a_export.triggered.connect(self.export_audio_mp3)
        a_show = QAction("Show / Hide Widget", self)
        a_show.triggered.connect(self.toggle_visible)
        a_settings = QAction("Settings…", self)
        a_settings.triggered.connect(lambda: self.open_settings())
        a_quit = QAction("Quit", self)
        a_quit.triggered.connect(self.quit_app)
        menu.addActions([a_export, a_show, a_settings])
        menu.addSeparator()
        menu.addAction(a_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if not self._tray_click_timer.isActive():
                self._tray_click_timer.start()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._tray_click_timer.stop()
            self._hidden_by_user = False
            self._apply_visibility()

    def toggle_visible(self) -> None:
        self._hidden_by_user = not self._hidden_by_user
        self._apply_visibility()

    def _start_watcher(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._watcher = QFileSystemWatcher([str(DATA_DIR)], self)
        if HISTORY_FILE.exists():
            self._watcher.addPath(str(HISTORY_FILE))
        self._watcher.directoryChanged.connect(lambda _: self.reload_history())
        self._watcher.fileChanged.connect(lambda _: self.reload_history())
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.reload_history)
        self._poll_timer.start(3000)

    def _start_http_server(self) -> None:
        bridge = self.bridge
        port = int(self.config.get("local_port", 18765))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                if self.path == "/new-reply":
                    try:
                        data = json.loads(raw_body.decode("utf-8"))
                    except Exception:
                        data = {}
                    bridge.new_reply_received.emit(
                        str(data.get("text", "")), bool(data.get("force", False))
                    )
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                elif self.path == "/speak-latest":
                    bridge.history_changed.emit()
                    bridge.speak_latest_requested.emit()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                elif self.path == "/show":
                    bridge.show_requested.emit()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, _fmt: str, *_args) -> None:
                return

        try:
            self._httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            t = threading.Thread(target=self._httpd.serve_forever, daemon=True)
            t.start()
        except Exception as exc:
            self.logger.warning("Local HTTP server failed to bind port %d: %s", port, exc)
            self._httpd = None

    def _start_media_keys(self) -> None:
        try:
            self._media_keys = MediaKeyListener(
                on_play_pause_single=self.bridge.play_pause_requested.emit,
                on_play_pause_double=self.bridge.speak_selection_requested.emit,
                on_stop=self.bridge.stop_requested.emit,
                on_next_tap=self.bridge.skip_next_requested.emit,
                on_next_hold=self.bridge.reply_next_requested.emit,
                on_prev_tap=self.bridge.skip_prev_requested.emit,
                on_prev_hold=self.bridge.reply_prev_requested.emit,
                is_active=lambda: (
                    bool(self.config.get("media_keys_enabled", True))
                    and (
                        self.tts.state in ("loading", "playing", "paused")
                        or is_antigravity_foreground()
                    )
                ),
            )
            self._media_keys.start()
        except Exception as exc:
            self.logger.warning("Media key listener unavailable: %s", exc)
            self._media_keys = None

    def _start_fullscreen_timer(self) -> None:
        self._fs_timer = QTimer(self)
        self._fs_timer.timeout.connect(self._check_fullscreen)
        self._fs_timer.start(800)

    def _check_fullscreen(self) -> None:
        if not bool(self.config.get("fullscreen_hide", True)):
            if self._hidden_by_fullscreen:
                self._hidden_by_fullscreen = False
                self._apply_visibility()
            return
        fs = is_foreground_fullscreen()
        if fs != self._hidden_by_fullscreen:
            self._hidden_by_fullscreen = fs
            self._apply_visibility()

    def _start_zorder_timer(self) -> None:
        self._zorder_timer = QTimer(self)
        self._zorder_timer.timeout.connect(self._keep_docked_on_top)
        self._zorder_timer.start(200)

    def _keep_docked_on_top(self) -> None:
        if (
            bool(self.config.get("docked_mode", False))
            and not self._hidden_by_user
            and not self._hidden_by_fullscreen
        ):
            for bar in self._bars:
                if bar.isVisible():
                    raise_above_taskbar(int(bar.winId()))

    def quit_app(self) -> None:
        self.toast.hide()
        self.toast.deleteLater()
        self.settings_win.hide()
        self.settings_win.deleteLater()
        for bar in self._bars:
            bar.hide()
            bar.deleteLater()
        self.tts.shutdown()
        if getattr(self, "_httpd", None):
            try:
                self._httpd.shutdown()
            except Exception:
                pass
        self._stop_hotkeys()
        if getattr(self, "_media_keys", None):
            self._media_keys.stop()
        if getattr(self, "tray", None):
            self.tray.hide()
        if self._guard:
            self._guard.release()
        QApplication.quit()


def main() -> int:
    if "--stop-hook" in sys.argv:
        import stop_hook
        stop_hook.main()
        return 0
    if "--offline-worker" in sys.argv:
        sys.argv = [a for a in sys.argv if a != "--offline-worker"]
        import offline_worker
        return offline_worker.main()

    guard = SingleInstanceGuard()
    if guard.already_running:
        cfg = load_config()
        notify_existing_instance(int(cfg.get("local_port", 18765)))
        return 0

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "MadSoftware.MadTTSWidget"
        )
    except Exception:
        pass
    logger = _setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("Mad TTS Widget")
    app.setWindowIcon(app_tray_icon())
    app.setQuitOnLastWindowClosed(False)
    _ctrl = MadTTSController(logger=logger, guard=guard)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
