"""Mad TTS Widget v1.3.0: Agents Tab, Custom Language Voices, Crash Reporter & Stability Fixes."""

from __future__ import annotations

import copy
import ctypes
import json
import logging
import os
import shutil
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
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from pynput import keyboard

from config_store import (
    APP_VERSION,
    BASE_DIR,
    BUILT_IN_SCRIPT_VOICES,
    DATA_DIR,
    DEFAULT_CONFIG,
    DEFAULT_PREVIEW_TEXT,
    GITHUB_REPO,
    HISTORY_FILE,
    LATEST_FILE,
    SCRIPT_LABELS,
    SPEED_OPTIONS,
    VOICE_CATALOG,
    load_config,
    load_history,
    save_config,
)
from crash_reporter import (
    CRASH_LOG_FILE,
    CrashReportDialog,
    enable_faulthandler,
    record_crash,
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
    connect_antigravity_hook,
    disconnect_antigravity_hook,
    fetch_latest_github_release,
    get_antigravity_hook_status,
    get_taskbar_band,
    is_antigravity_foreground,
    is_foreground_fullscreen,
    is_microphone_in_use,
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


def _setup_logging(debug: bool = False) -> logging.Logger:
    enable_faulthandler()
    logger = logging.getLogger("agy_tts")
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    if not logger.handlers:
        handler = RotatingFileHandler(
            LOG_FILE, maxBytes=512 * 1024, backupCount=2, encoding="utf-8"
        )
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        handler.setFormatter(fmt)
        logger.addHandler(handler)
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
    padding: 5px 8px;
    min-width: 130px;
    max-width: 150px;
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
QLineEdit, QSpinBox {
    background-color: #1E222A;
    color: #F1F5F9;
    border: 1px solid #2D3440;
    border-radius: 8px;
    padding: 5px 10px;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12px;
}
QLineEdit:focus, QSpinBox:focus {
    border-color: #3B82F6;
}
QFrame#AgentCard, QFrame#SettingCard {
    background-color: #1B1F27;
    border: 1px solid #2A313E;
    border-radius: 10px;
}
QFrame#SettingRow {
    background-color: #141926;
    border: 1px solid #1E2738;
    border-radius: 9px;
}
QFrame#SettingRow:hover {
    background-color: #1A2234;
    border-color: #334155;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #3B82F6;
    border-color: #60A5FA;
}
QLabel#StatusOk {
    color: #4ADE80;
    font-weight: 600;
    font-size: 11px;
}
QLabel#StatusWarn {
    color: #FBBF24;
    font-weight: 600;
    font-size: 11px;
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
    """Resizable 5-tab Settings window (Audio | Widget | Hotkeys | Agents | Advanced)."""

    def __init__(self, ctrl: "MadTTSController") -> None:
        super().__init__(None)
        self.ctrl = ctrl
        self.setObjectName("SettingsDialog")
        self.setWindowTitle(f"Mad TTS Widget — Settings (v{APP_VERSION})")
        self.setWindowIcon(app_tray_icon())
        self.setMinimumSize(530, 540)
        self.resize(560, 630)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )

        self._all_voices: list[dict[str, str]] = load_cached_voices()
        self._fetch_thread: FetchVoicesThread | None = None
        self._update_thread: _UpdateCheckThread | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self._build_audio_tab()
        self._build_widget_tab()
        self._build_hotkeys_tab()
        self._build_agents_tab()
        self._build_advanced_tab()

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

    @staticmethod
    def _wrap_scroll(inner: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner.setMaximumWidth(660)
        inner.setStyleSheet("background: transparent;")
        holder = QWidget()
        holder.setStyleSheet("background: transparent;")
        h_lay = QHBoxLayout(holder)
        h_lay.setContentsMargins(0, 0, 0, 0)
        h_lay.setSpacing(0)
        h_lay.addStretch(1)
        h_lay.addWidget(inner, 10)
        h_lay.addStretch(1)
        scroll.setWidget(holder)
        return scroll

    @staticmethod
    def _compact_combo(combo: QComboBox, min_chars: int = 10) -> QComboBox:
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        combo.setMinimumContentsLength(min_chars)
        return combo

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
        eng_lbl.setFixedWidth(68)
        self.engine_combo = self._compact_combo(QComboBox())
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
        l_lbl.setFixedWidth(68)
        self.lang_combo = self._compact_combo(QComboBox())
        self.lang_combo.currentIndexChanged.connect(self._populate_voices)
        self.load_voices_btn = QPushButton("Load All 300+")
        self.load_voices_btn.setToolTip("Download full Microsoft neural voice list")
        self.load_voices_btn.clicked.connect(self._on_load_all_voices)
        lang_row.addWidget(l_lbl)
        lang_row.addWidget(self.lang_combo, 1)
        lang_row.addWidget(self.load_voices_btn)
        layout.addLayout(lang_row)

        # Voice
        voice_row = QHBoxLayout()
        voice_row.setSpacing(8)
        v_lbl = QLabel("Voice")
        v_lbl.setObjectName("MutedLabel")
        v_lbl.setFixedWidth(68)
        self.voice_combo = self._compact_combo(QComboBox())
        self.voice_combo.currentIndexChanged.connect(self._on_voice_changed)
        voice_row.addWidget(v_lbl)
        voice_row.addWidget(self.voice_combo, 1)
        layout.addLayout(voice_row)

        # Live Custom-Text Preview (any language)
        prev_row = QHBoxLayout()
        prev_row.setSpacing(8)
        p_lbl = QLabel("Preview")
        p_lbl.setObjectName("MutedLabel")
        p_lbl.setFixedWidth(68)
        self.preview_input = QLineEdit()
        self.preview_input.setPlaceholderText("Type any text in any language to preview…")
        self.preview_input.editingFinished.connect(self._on_preview_text_changed)
        self.preview_btn = QPushButton("Preview")
        self.preview_btn.setObjectName("PrimaryBtn")
        self.preview_btn.clicked.connect(self._on_preview)
        prev_row.addWidget(p_lbl)
        prev_row.addWidget(self.preview_input, 1)
        prev_row.addWidget(self.preview_btn)
        layout.addLayout(prev_row)

        # Output device
        dev_row = QHBoxLayout()
        dev_row.setSpacing(8)
        d_lbl = QLabel("Output")
        d_lbl.setObjectName("MutedLabel")
        d_lbl.setFixedWidth(68)
        self.device_combo = self._compact_combo(QComboBox())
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
        s_lbl.setFixedWidth(68)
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
        vol_lbl.setFixedWidth(68)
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

        # Custom Curated Language-to-Voice Profiles
        prof_card = QFrame()
        prof_card.setObjectName("SettingCard")
        prof_lay = QVBoxLayout(prof_card)
        prof_lay.setContentsMargins(12, 10, 12, 10)
        prof_lay.setSpacing(8)

        prof_title = QLabel("Your Curated Language Voices")
        prof_title.setObjectName("SectionTitle")
        prof_lay.addWidget(prof_title)

        prof_sub = QLabel(
            "Assign your preferred voice for each language (e.g. English → Andrew, Bangla → Pradeep, Hindi → Swara)."
        )
        prof_sub.setObjectName("MutedLabel")
        prof_sub.setWordWrap(True)
        prof_lay.addWidget(prof_sub)

        prof_row = QHBoxLayout()
        prof_row.setSpacing(6)
        self.script_combo = self._compact_combo(QComboBox(), 8)
        for sk, slabel in SCRIPT_LABELS:
            self.script_combo.addItem(slabel, sk)
        self.script_combo.currentIndexChanged.connect(self._populate_script_voices)
        self.script_voice_combo = self._compact_combo(QComboBox(), 10)
        prof_row.addWidget(self.script_combo, 2)
        prof_row.addWidget(self.script_voice_combo, 3)
        prof_lay.addLayout(prof_row)

        prof_btn_row = QHBoxLayout()
        prof_btn_row.setSpacing(6)
        self.assign_lang_btn = QPushButton("+ Add / Update")
        self.assign_lang_btn.setObjectName("PrimaryBtn")
        self.assign_lang_btn.clicked.connect(self._on_assign_language_voice)
        self.preview_lang_btn = QPushButton("Preview")
        self.preview_lang_btn.clicked.connect(self._on_preview_script_voice)
        prof_btn_row.addWidget(self.assign_lang_btn)
        prof_btn_row.addWidget(self.preview_lang_btn)
        prof_btn_row.addStretch(1)
        prof_lay.addLayout(prof_btn_row)

        self.lang_rules_container = QWidget()
        self.lang_rules_container.setStyleSheet("background: transparent;")
        self.lang_rules_layout = QVBoxLayout(self.lang_rules_container)
        self.lang_rules_layout.setContentsMargins(0, 2, 0, 0)
        self.lang_rules_layout.setSpacing(5)
        prof_lay.addWidget(self.lang_rules_container)

        self.lang_map_summary = QLabel(
            "No custom overrides yet — pick a language & voice above and click + Add / Update."
        )
        self.lang_map_summary.setObjectName("MutedLabel")
        self.lang_map_summary.setWordWrap(True)
        prof_lay.addWidget(self.lang_map_summary)

        layout.addWidget(prof_card)

        layout.addStretch(1)
        self._populate_lang_filter()
        self._populate_voices()
        self._populate_script_voices()
        self.tabs.addTab(self._wrap_scroll(tab), "Audio")

    def _build_widget_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        app_lbl = QLabel("Appearance & Taskbar")
        app_lbl.setObjectName("SectionTitle")
        layout.addWidget(app_lbl)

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
        div2 = QFrame()
        div2.setObjectName("HDivider")
        layout.addWidget(div2)

        play_lbl = QLabel("Playback & Automation")
        play_lbl.setObjectName("SectionTitle")
        layout.addWidget(play_lbl)

        self.auto_speak_toggle = self._add_toggle_row(
            layout,
            "Auto-speak new replies",
            "Reads each new Antigravity reply automatically",
            lambda c: self.ctrl.set_auto_speak(c),
        )
        self.queue_replies_toggle = self._add_toggle_row(
            layout,
            "Queue new replies instead of interrupting",
            "When ON, holds new replies while playing or paused. When OFF, interrupts immediately.",
            lambda c: self.ctrl.set_queue_replies(c),
        )
        self.mic_pause_toggle = self._add_toggle_row(
            layout,
            "Auto-pause while microphone is active",
            "Pauses playback & holds Auto-Speak during Antigravity Record / Voice Mode",
            lambda c: self.ctrl.set_pause_on_mic_active(c),
        )

        div3 = QFrame()
        div3.setObjectName("HDivider")
        layout.addWidget(div3)

        ctl_lbl = QLabel("Controls & Startup")
        ctl_lbl.setObjectName("SectionTitle")
        layout.addWidget(ctl_lbl)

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
        self.tabs.addTab(self._wrap_scroll(tab), "Widget")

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
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_inner = QWidget()
        scroll_inner.setStyleSheet("background: transparent;")
        hk_layout = QVBoxLayout(scroll_inner)
        hk_layout.setContentsMargins(0, 2, 14, 2)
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
            row_frame = QFrame()
            row_frame.setObjectName("SettingRow")
            row = QHBoxLayout(row_frame)
            row.setContentsMargins(10, 5, 8, 5)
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
            hk_layout.addWidget(row_frame)

        hk_layout.addStretch(1)
        scroll.setWidget(scroll_inner)
        scroll.setMinimumHeight(180)
        layout.addWidget(scroll, 1)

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

        tab.setMaximumWidth(660)
        tab.setStyleSheet("background: transparent;")
        holder = QWidget()
        holder.setStyleSheet("background: transparent;")
        h_lay = QHBoxLayout(holder)
        h_lay.setContentsMargins(0, 0, 0, 0)
        h_lay.setSpacing(0)
        h_lay.addStretch(1)
        h_lay.addWidget(tab, 10)
        h_lay.addStretch(1)
        self.tabs.addTab(holder, "Hotkeys")

    def _build_agents_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Card 1: Google Antigravity One-Click Integration
        ag_card = QFrame()
        ag_card.setObjectName("AgentCard")
        ag_lay = QVBoxLayout(ag_card)
        ag_lay.setContentsMargins(12, 10, 12, 10)
        ag_lay.setSpacing(8)

        ag_head = QHBoxLayout()
        ag_title = QLabel("Google Antigravity (Native Stop Hook)")
        ag_title.setObjectName("SectionTitle")
        self.ag_status_lbl = QLabel("Checking…")
        ag_head.addWidget(ag_title, 1)
        ag_head.addWidget(self.ag_status_lbl)
        ag_lay.addLayout(ag_head)

        ag_desc = QLabel(
            "Connects Mad TTS Widget to Antigravity's native Stop hook in "
            "%USERPROFILE%\\.gemini\\config\\hooks.json and adds a Windows Start Menu shortcut."
        )
        ag_desc.setObjectName("MutedLabel")
        ag_desc.setWordWrap(True)
        ag_lay.addWidget(ag_desc)

        ag_btns = QHBoxLayout()
        ag_btns.setSpacing(8)
        self.ag_connect_btn = QPushButton("Connect to Antigravity")
        self.ag_connect_btn.setObjectName("PrimaryBtn")
        self.ag_connect_btn.clicked.connect(self._on_connect_ag)
        self.ag_disconnect_btn = QPushButton("Disconnect")
        self.ag_disconnect_btn.clicked.connect(self._on_disconnect_ag)
        self.ag_test_btn = QPushButton("Test Speech")
        self.ag_test_btn.clicked.connect(self._on_test_ag_reply)
        ag_btns.addWidget(self.ag_connect_btn)
        ag_btns.addWidget(self.ag_disconnect_btn)
        ag_btns.addWidget(self.ag_test_btn)
        ag_btns.addStretch(1)
        ag_lay.addLayout(ag_btns)
        layout.addWidget(ag_card)

        # Card 2: Claude Code, OpenAI Codex, OpenCode & Other CLI Agents
        other_card = QFrame()
        other_card.setObjectName("AgentCard")
        other_lay = QVBoxLayout(other_card)
        other_lay.setContentsMargins(12, 10, 12, 10)
        other_lay.setSpacing(8)

        other_title = QLabel("Claude Code, OpenAI Codex, OpenCode & Any CLI Agent")
        other_title.setObjectName("SectionTitle")
        other_lay.addWidget(other_title)

        other_desc = QLabel(
            "Copy this setup prompt or save the .md blueprint, then paste it into Claude Code, "
            "ChatGPT Codex, OpenCode, or any Windows CLI agent—it will wire its own completion hook "
            "to Mad TTS Widget automatically."
        )
        other_desc.setObjectName("MutedLabel")
        other_desc.setWordWrap(True)
        other_lay.addWidget(other_desc)

        other_btns = QHBoxLayout()
        other_btns.setSpacing(8)
        self.copy_prompt_btn = QPushButton("Copy Setup Prompt")
        self.copy_prompt_btn.setObjectName("PrimaryBtn")
        self.copy_prompt_btn.clicked.connect(self._on_copy_agent_prompt)
        self.save_md_btn = QPushButton("Save .md Blueprint…")
        self.save_md_btn.clicked.connect(self._on_save_agent_md)
        other_btns.addWidget(self.copy_prompt_btn)
        other_btns.addWidget(self.save_md_btn)
        other_btns.addStretch(1)
        other_lay.addLayout(other_btns)
        layout.addWidget(other_card)

        # Card 3: Direct Guides & Support
        guides_card = QFrame()
        guides_card.setObjectName("AgentCard")
        g_lay = QVBoxLayout(guides_card)
        g_lay.setContentsMargins(12, 10, 12, 10)
        g_lay.setSpacing(8)

        g_title = QLabel("Guides & Documentation")
        g_title.setObjectName("SectionTitle")
        g_lay.addWidget(g_title)

        g_btns = QHBoxLayout()
        g_btns.setSpacing(8)
        btn_qs = QPushButton("Quickstart Guide")
        btn_qs.clicked.connect(self._on_open_quickstart)
        btn_web = QPushButton("Website Tutorials")
        btn_web.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl("https://drmad14.github.io/mad-tts-widget/#tutorials")
            )
        )
        btn_gh = QPushButton("GitHub Repo")
        btn_gh.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(f"https://github.com/{GITHUB_REPO}"))
        )
        btn_iss = QPushButton("Report Issue")
        btn_iss.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl(f"https://github.com/{GITHUB_REPO}/issues")
            )
        )
        g_btns.addWidget(btn_qs)
        g_btns.addWidget(btn_web)
        g_btns.addWidget(btn_gh)
        g_btns.addWidget(btn_iss)
        g_lay.addLayout(g_btns)
        layout.addWidget(guides_card)

        layout.addStretch(1)
        self._refresh_ag_status()
        self.tabs.addTab(self._wrap_scroll(tab), "Agents")

    def _build_advanced_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        clean_lbl = QLabel("Speech Cleaning")
        clean_lbl.setObjectName("SectionTitle")
        layout.addWidget(clean_lbl)

        self.omit_code_toggle = self._add_toggle_row(
            layout,
            "Omit fenced code blocks",
            'Replaces ```code``` blocks with "Code block omitted"',
            lambda _c: self._on_advanced_changed(),
        )
        self.strip_urls_toggle = self._add_toggle_row(
            layout,
            "Strip raw URLs",
            "Skips reading long https:// links aloud",
            lambda _c: self._on_advanced_changed(),
        )
        self.strip_md_toggle = self._add_toggle_row(
            layout,
            "Strip Markdown formatting",
            "Removes *, #, >, table pipes, and link syntax",
            lambda _c: self._on_advanced_changed(),
        )

        div = QFrame()
        div.setObjectName("HDivider")
        layout.addWidget(div)

        eng_lbl = QLabel("Engine & History")
        eng_lbl.setObjectName("SectionTitle")
        layout.addWidget(eng_lbl)

        # Trigger phrases
        trig_row = QHBoxLayout()
        trig_row.setSpacing(8)
        trig_lbl = QLabel("Trigger Phrases")
        trig_lbl.setObjectName("MutedLabel")
        trig_lbl.setFixedWidth(120)
        self.trigger_phrases_edit = QLineEdit()
        self.trigger_phrases_edit.setPlaceholderText("read this aloud, /speak")
        self.trigger_phrases_edit.editingFinished.connect(self._on_advanced_changed)
        trig_row.addWidget(trig_lbl)
        trig_row.addWidget(self.trigger_phrases_edit, 1)
        layout.addLayout(trig_row)

        def _spin_row(label: str, lo: int, hi: int, suffix: str = "") -> QSpinBox:
            r = QHBoxLayout()
            r.setSpacing(8)
            lbl = QLabel(label)
            lbl.setObjectName("MutedLabel")
            lbl.setFixedWidth(120)
            sp = QSpinBox()
            sp.setRange(lo, hi)
            if suffix:
                sp.setSuffix(suffix)
            sp.valueChanged.connect(lambda _v: self._on_advanced_changed())
            r.addWidget(lbl)
            r.addWidget(sp)
            r.addStretch(1)
            layout.addLayout(r)
            return sp

        self.max_history_spin = _spin_row("Max Saved Replies", 1, 50)
        self.chunk_chars_spin = _spin_row("Chunk Max Chars", 80, 600, " chars")
        self.chunk_timeout_spin = _spin_row("Chunk Timeout", 5, 60, " sec")
        self.chunk_retries_spin = _spin_row("Chunk Retries", 0, 5)
        self.local_port_spin = _spin_row("Local HTTP Port", 1024, 65535)

        port_note = QLabel("Restart Mad TTS Widget after changing Local HTTP Port.")
        port_note.setObjectName("MutedLabel")
        layout.addWidget(port_note)

        div_diag = QFrame()
        div_diag.setObjectName("HDivider")
        layout.addWidget(div_diag)

        diag_lbl = QLabel("Diagnostics")
        diag_lbl.setObjectName("SectionTitle")
        layout.addWidget(diag_lbl)

        self.debug_log_toggle = self._add_toggle_row(
            layout,
            "Verbose debug logging",
            "Writes detailed diagnostic events to app.log",
            lambda _c: self._on_advanced_changed(),
        )

        reset_row = QHBoxLayout()
        reset_row.addStretch(1)
        self.reset_all_btn = QPushButton("Reset All Settings to Defaults")
        self.reset_all_btn.clicked.connect(self._on_reset_all_defaults)
        reset_row.addWidget(self.reset_all_btn)
        layout.addLayout(reset_row)

        layout.addStretch(1)
        self.tabs.addTab(self._wrap_scroll(tab), "Advanced")

    def _add_toggle_row(
        self,
        parent_layout: QVBoxLayout,
        title: str,
        subtitle: str | None,
        slot,
    ) -> ToggleSwitch:
        frame = QFrame()
        frame.setObjectName("SettingRow")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(12)
        if subtitle:
            col = QVBoxLayout()
            col.setSpacing(2)
            t = QLabel(title)
            s = QLabel(subtitle)
            s.setObjectName("MutedLabel")
            s.setWordWrap(True)
            col.addWidget(t)
            col.addWidget(s)
            row.addLayout(col, 1)
        else:
            row.addWidget(QLabel(title), 1)
        toggle = ToggleSwitch()
        toggle.toggled.connect(slot)
        row.addWidget(toggle)
        parent_layout.addWidget(frame)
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
        lv = self.ctrl.config.get("language_voices", {})
        if isinstance(lv, dict) and lv:
            self.lang_combo.addItem(f"My Curated Voices ({len(lv)})", "my_curated")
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
        if mode == "my_curated":
            lv = self.ctrl.config.get("language_voices", {})
            label_map = dict(SCRIPT_LABELS)
            seen_v: set[str] = set()
            for sk, vid in (lv.items() if isinstance(lv, dict) else []):
                if vid and vid not in seen_v:
                    self.voice_combo.addItem(f"{vid} ({label_map.get(sk, sk)})", vid)
                    seen_v.add(vid)
            if not seen_v:
                for vid, label in VOICE_CATALOG:
                    self.voice_combo.addItem(label, vid)
        elif mode == "curated" or not self._all_voices:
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
        self._populate_script_voices()
        self._refresh_devices()
        self._refresh_lang_map_summary()
        self._refresh_ag_status()

        self.preview_input.blockSignals(True)
        self.preview_input.setText(str(cfg.get("preview_text", DEFAULT_PREVIEW_TEXT)))
        self.preview_input.setCursorPosition(0)
        self.preview_input.blockSignals(False)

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
            (self.queue_replies_toggle, bool(cfg.get("queue_replies", False))),
            (self.mic_pause_toggle, bool(cfg.get("pause_on_mic_active", True))),
            (self.media_keys_toggle, bool(cfg.get("media_keys_enabled", True))),
            (self.lock_toggle, bool(cfg.get("position_locked", False))),
            (self.startup_toggle, is_startup_enabled()),
            (self.omit_code_toggle, bool(cfg.get("omit_code_blocks", True))),
            (self.strip_urls_toggle, bool(cfg.get("strip_urls", True))),
            (self.strip_md_toggle, bool(cfg.get("strip_markdown", True))),
            (self.debug_log_toggle, bool(cfg.get("debug_logging", False))),
        ]
        for tog, val in pairs:
            tog.blockSignals(True)
            tog.setChecked(val)
            tog.blockSignals(False)

        self.all_mon_toggle.setEnabled(bool(cfg.get("docked_mode", False)))

        phrases = cfg.get("trigger_phrases", DEFAULT_CONFIG["trigger_phrases"])
        self.trigger_phrases_edit.blockSignals(True)
        self.trigger_phrases_edit.setText(", ".join(phrases))
        self.trigger_phrases_edit.blockSignals(False)

        for spin, key, dflt in (
            (self.max_history_spin, "max_history", 10),
            (self.chunk_chars_spin, "chunk_max_chars", 240),
            (self.chunk_timeout_spin, "chunk_timeout_sec", 15),
            (self.chunk_retries_spin, "chunk_retries", 2),
            (self.local_port_spin, "local_port", 18765),
        ):
            spin.blockSignals(True)
            spin.setValue(int(cfg.get(key, dflt)))
            spin.blockSignals(False)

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
        self._populate_script_voices()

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

    def _on_preview_text_changed(self) -> None:
        txt = self.preview_input.text().strip() or DEFAULT_PREVIEW_TEXT
        self.ctrl.config["preview_text"] = txt
        save_config(self.ctrl.config)

    def _on_preview(self) -> None:
        voice = self.voice_combo.currentData() or self.ctrl.config["voice"]
        sample = self.preview_input.text().strip() or DEFAULT_PREVIEW_TEXT
        self.ctrl.config["preview_text"] = sample
        save_config(self.ctrl.config)
        self.ctrl._show_toast("Previewing voice…", 1200)
        self.ctrl.tts.preview_voice(
            voice,
            float(self.ctrl.config["speed"]),
            int(self.ctrl.config["volume"]),
            text=sample,
            auto_detect_language=bool(self.ctrl.config.get("auto_detect_language", True)),
            language_voices=self.ctrl.config.get("language_voices", {}),
            chunk_timeout=float(self.ctrl.config.get("chunk_timeout_sec", 8)),
            chunk_retries=int(self.ctrl.config.get("chunk_retries", 2)),
        )

    @staticmethod
    def _voice_matches_script(voice_id: str, script: str) -> bool:
        pref = (voice_id or "").split("-")[0].lower()
        mapping = {
            "latin": {"en", "es", "fr", "de", "it", "pt", "nl", "sv", "da", "nb", "fi", "pl", "tr", "vi", "id", "ms"},
            "bengali": {"bn"},
            "devanagari": {"hi", "mr", "ne", "sa"},
            "arabic": {"ar", "fa", "ur"},
            "japanese": {"ja"},
            "korean": {"ko"},
            "cjk": {"zh", "yue"},
            "cyrillic": {"ru", "uk", "bg", "sr"},
        }
        return pref in mapping.get(script, set())

    def _populate_script_voices(self) -> None:
        script = self.script_combo.currentData() or "latin"
        cur = self.script_voice_combo.currentData() if self.script_voice_combo.count() else None
        self.script_voice_combo.blockSignals(True)
        self.script_voice_combo.clear()
        seen: set[str] = set()
        for vid, label in BUILT_IN_SCRIPT_VOICES.get(script, VOICE_CATALOG):
            self.script_voice_combo.addItem(label, vid)
            seen.add(vid)
        for v in self._all_voices:
            vid = v.get("id", "")
            if vid and vid not in seen and self._voice_matches_script(vid, script):
                self.script_voice_combo.addItem(v.get("label", vid), vid)
                seen.add(vid)
        if not seen:
            for vid, label in VOICE_CATALOG:
                self.script_voice_combo.addItem(label, vid)
                seen.add(vid)
        if cur:
            idx = self.script_voice_combo.findData(cur)
            if idx >= 0:
                self.script_voice_combo.setCurrentIndex(idx)
        self.script_voice_combo.blockSignals(False)

    def _on_preview_script_voice(self) -> None:
        script = self.script_combo.currentData() or "latin"
        voice = self.script_voice_combo.currentData()
        if not voice:
            return
        samples = {
            "latin": "Hello! This is how your English voice will sound.",
            "bengali": "নমস্কার! আপনার বাংলা ভয়েস ঠিক এইরকম শোনাবে।",
            "devanagari": "नमस्ते! आपकी हिंदी आवाज़ कुछ इस तरह सुनाई देगी।",
            "arabic": "مرحبا! هكذا سيبدو صوتك باللغة العربية.",
            "japanese": "こんにちは！日本語の音声はこのように聞こえます。",
            "korean": "안녕하세요! 한국어 음성은 이렇게 들립니다.",
            "cjk": "你好！这是您的中文语音效果。",
            "cyrillic": "Привет! Вот так будет звучать ваш русский голос.",
        }
        self.ctrl._show_toast("Previewing voice…", 1200)
        self.ctrl.tts.preview_voice(
            voice,
            float(self.ctrl.config["speed"]),
            int(self.ctrl.config["volume"]),
            text=samples.get(script, DEFAULT_PREVIEW_TEXT),
            auto_detect_language=False,
            chunk_timeout=float(self.ctrl.config.get("chunk_timeout_sec", 8)),
        )

    def _on_assign_language_voice(self) -> None:
        script = self.script_combo.currentData()
        voice = self.script_voice_combo.currentData()
        if not script or not voice:
            return
        self.ctrl.config.setdefault("language_voices", {})[script] = voice
        save_config(self.ctrl.config)
        self._populate_lang_filter()
        self._refresh_lang_map_summary()
        self.ctrl._show_toast("Saved language voice ✓", 1200)

    def _on_remove_language_voice(self, script: str) -> None:
        lv = self.ctrl.config.get("language_voices", {})
        if isinstance(lv, dict) and script in lv:
            del lv[script]
            save_config(self.ctrl.config)
            self._populate_lang_filter()
            self._refresh_lang_map_summary()

    def _refresh_lang_map_summary(self) -> None:
        while self.lang_rules_layout.count():
            item = self.lang_rules_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        lv = self.ctrl.config.get("language_voices", {})
        if not isinstance(lv, dict) or not any(lv.values()):
            self.lang_rules_container.setVisible(False)
            self.lang_map_summary.setVisible(True)
            self.lang_map_summary.setText(
                "No custom overrides yet — pick a language & voice above and click + Add / Update."
            )
            return

        self.lang_map_summary.setVisible(False)
        self.lang_rules_container.setVisible(True)
        label_map = dict(SCRIPT_LABELS)
        friendly_map: dict[str, str] = {}
        for lst in BUILT_IN_SCRIPT_VOICES.values():
            for vid, lbl in lst:
                friendly_map[vid] = lbl
        for v in self._all_voices:
            if v.get("id"):
                friendly_map.setdefault(v["id"], v.get("label", v["id"]))

        for sk, vid in lv.items():
            if not vid:
                continue
            row_frame = QFrame()
            row_frame.setObjectName("SettingRow")
            r_lay = QHBoxLayout(row_frame)
            r_lay.setContentsMargins(10, 5, 8, 5)
            r_lay.setSpacing(8)
            s_lbl = QLabel(f"{label_map.get(sk, sk)}  →  {friendly_map.get(vid, vid)}")
            rm_btn = QPushButton("×")
            rm_btn.setObjectName("ClearBtn")
            rm_btn.setToolTip("Remove override")
            rm_btn.clicked.connect(lambda _c=False, k=sk: self._on_remove_language_voice(k))
            r_lay.addWidget(s_lbl, 1)
            r_lay.addWidget(rm_btn)
            self.lang_rules_layout.addWidget(row_frame)

    def _refresh_ag_status(self) -> None:
        ok, info = get_antigravity_hook_status()
        if ok:
            self.ag_status_lbl.setText("Connected ✓")
            self.ag_status_lbl.setObjectName("StatusOk")
        else:
            self.ag_status_lbl.setText("Not connected")
            self.ag_status_lbl.setObjectName("StatusWarn")
        self.ag_status_lbl.style().unpolish(self.ag_status_lbl)
        self.ag_status_lbl.style().polish(self.ag_status_lbl)
        self.ag_status_lbl.setToolTip(info)

    def _on_connect_ag(self) -> None:
        ok, msg = connect_antigravity_hook(BASE_DIR, EXE_FILE)
        self._refresh_ag_status()
        self.ctrl._show_toast("Antigravity connected ✓" if ok else f"Failed: {msg[:36]}", 2200)

    def _on_disconnect_ag(self) -> None:
        ok, _msg = disconnect_antigravity_hook()
        self._refresh_ag_status()
        self.ctrl._show_toast("Antigravity disconnected" if ok else "Disconnect failed", 1800)

    def _on_test_ag_reply(self) -> None:
        self.ctrl._on_new_reply(
            "Mad TTS Widget is connected and ready for Google Antigravity.",
            force=True,
        )

    def _on_copy_agent_prompt(self) -> None:
        port = int(self.ctrl.config.get("local_port", 18765))
        install_dir = str(BASE_DIR)
        prompt = (
            f"Connect yourself to my Mad TTS Widget installed at {install_dir} "
            f"(blueprint: https://drmad14.github.io/mad-tts-widget/assets/claude-codex-adapter.md):\n"
            f"1. Create a tiny completion hook/notify bridge script that strips markdown/code/URLs from your latest assistant reply, "
            f"updates {install_dir}\\data\\latest_reply.txt and {install_dir}\\data\\history.json (rolling last 10), "
            f"and POSTs {{\"text\": cleaned, \"force\": false}} to http://127.0.0.1:{port}/new-reply.\n"
            f"2. Wire it into your active agent config (~/.claude/settings.json Stop hook for Claude Code, "
            f"~/.codex/config.toml notify for OpenAI Codex, or your CLI's post-reply hook) without overwriting existing settings.\n"
            f"3. Test the hook against http://127.0.0.1:{port}/new-reply."
        )
        cb = QApplication.clipboard()
        if cb:
            cb.setText(prompt)
            self.ctrl._show_toast("Setup prompt copied ✓")

    def _on_save_agent_md(self) -> None:
        src = BASE_DIR / "CLAUDE-CODEX-SETUP.md"
        if not src.exists():
            src = BASE_DIR / "docs" / "assets" / "claude-codex-adapter.md"
        out_str, _ = QFileDialog.getSaveFileName(
            self,
            "Save Agent Setup Blueprint",
            str(BASE_DIR / "CLAUDE-CODEX-SETUP.md"),
            "Markdown (*.md)",
        )
        if not out_str:
            return
        if src.exists():
            shutil.copyfile(src, out_str)
        else:
            port = int(self.ctrl.config.get("local_port", 18765))
            Path(out_str).write_text(
                f"# Mad TTS Widget Agent Setup\n\n"
                f"POST `{{\"text\": \"...\", \"force\": false}}` to `http://127.0.0.1:{port}/new-reply` "
                f"and update `data/latest_reply.txt` + `data/history.json`.\n"
                f"Full blueprint: https://drmad14.github.io/mad-tts-widget/assets/claude-codex-adapter.md\n",
                encoding="utf-8",
            )
        self.ctrl._show_toast("Saved .md blueprint ✓")

    def _on_open_quickstart(self) -> None:
        qs = BASE_DIR / "QUICKSTART.md"
        if qs.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(qs)))
        else:
            QDesktopServices.openUrl(
                QUrl("https://drmad14.github.io/mad-tts-widget/#tutorials")
            )

    def _on_advanced_changed(self) -> None:
        cfg = self.ctrl.config
        cfg["omit_code_blocks"] = self.omit_code_toggle.isChecked()
        cfg["strip_urls"] = self.strip_urls_toggle.isChecked()
        cfg["strip_markdown"] = self.strip_md_toggle.isChecked()
        cfg["trigger_phrases"] = [
            p.strip()
            for p in self.trigger_phrases_edit.text().split(",")
            if p.strip()
        ] or list(DEFAULT_CONFIG["trigger_phrases"])
        cfg["max_history"] = int(self.max_history_spin.value())
        cfg["chunk_max_chars"] = int(self.chunk_chars_spin.value())
        cfg["chunk_timeout_sec"] = int(self.chunk_timeout_spin.value())
        cfg["chunk_retries"] = int(self.chunk_retries_spin.value())
        cfg["local_port"] = int(self.local_port_spin.value())
        dbg = self.debug_log_toggle.isChecked()
        cfg["debug_logging"] = dbg
        self.ctrl.logger.setLevel(logging.DEBUG if dbg else logging.INFO)
        save_config(cfg)

    def _on_reset_all_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "Reset All Settings",
            "Reset all Mad TTS Widget settings (voice, hotkeys, curated languages, and advanced options) to defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.ctrl.reset_all_settings()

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
        self._mic_active = False
        self._paused_by_mic = False
        self._mic_deferred_reply: str | None = None
        self._mic_release_timer = QTimer(self)
        self._mic_release_timer.setSingleShot(True)
        self._mic_release_timer.setInterval(700)
        self._mic_release_timer.timeout.connect(self._release_mic_hold)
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
            self._start_mic_timer()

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
        if (
            state == "playing"
            and bool(self.config.get("pause_on_mic_active", True))
            and self._mic_active
        ):
            self.tts.pause()
            self._paused_by_mic = True
            self._on_status_changed("Paused (Mic active)")
            return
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
            language_voices=self.config.get("language_voices", {}),
            chunk_max_chars=int(self.config.get("chunk_max_chars", 240)),
            chunk_timeout=float(self.config.get("chunk_timeout_sec", 8)),
            chunk_retries=int(self.config.get("chunk_retries", 2)),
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

    def _clean_text(self, raw: str) -> str:
        return clean_for_speech(
            raw,
            omit_code_blocks=bool(self.config.get("omit_code_blocks", True)),
            strip_urls=bool(self.config.get("strip_urls", True)),
            strip_markdown=bool(self.config.get("strip_markdown", True)),
        )

    def _finish_selection_play(self, old_text: str) -> None:
        cb = QApplication.clipboard()
        new_text = cb.text() if cb else ""
        if cb is not None and old_text:
            cb.setText(old_text)
        cleaned = self._clean_text(new_text)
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
            language_voices=self.config.get("language_voices", {}),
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
        cleaned = self._clean_text(raw)
        if not cleaned:
            self._on_status_changed("Clipboard has no readable text")
            return
        self._last_spoken_text = cleaned
        self._speak_opts(cleaned)

    def stop_all(self) -> None:
        self._reply_queue.clear()
        self._mic_deferred_reply = None
        self.tts.stop()

    def _on_new_reply(self, text: str, force: bool) -> None:
        self.reload_history()
        text = text.strip()
        if not text:
            return
        if not force and not bool(self.config.get("auto_speak", False)):
            return

        if (
            not force
            and bool(self.config.get("pause_on_mic_active", True))
            and self._mic_active
        ):
            self._mic_deferred_reply = text
            self._on_status_changed("Held (Mic active)")
            return

        queue_mode = bool(self.config.get("queue_replies", False))
        # When queue_replies is ON, hold new replies while loading, playing, or paused.
        # When OFF, interrupt immediately.
        if queue_mode and self.tts.state in ("loading", "playing", "paused"):
            if not self._reply_queue or self._reply_queue[-1] != text:
                self._reply_queue.append(text)
            self._on_status_changed(f"Speaking ({len(self._reply_queue)} queued)")
        else:
            self._reply_queue.clear()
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

    def set_queue_replies(self, enabled: bool) -> None:
        self.config["queue_replies"] = bool(enabled)
        save_config(self.config)
        self.settings_win.sync_from_config()

    def set_pause_on_mic_active(self, enabled: bool) -> None:
        self.config["pause_on_mic_active"] = bool(enabled)
        save_config(self.config)
        if not enabled:
            self._mic_active = False
            self._mic_release_timer.stop()
            self._mic_deferred_reply = None
        self.settings_win.sync_from_config()

    def reset_all_settings(self) -> None:
        self.config = copy.deepcopy(DEFAULT_CONFIG)
        save_config(self.config)
        self.logger.setLevel(logging.INFO)
        self.tts.set_audio_device("default")
        self.tts.set_volume(100)
        self.tts.set_speed(float(self.config["speed"]))
        self.reload_hotkeys()
        self.settings_win.sync_from_config()
        self.rebuild_bars()
        self._show_toast("All settings reset to defaults")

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

    def _start_mic_timer(self) -> None:
        self._mic_timer = QTimer(self)
        self._mic_timer.timeout.connect(self._check_microphone)
        self._mic_timer.start(300)

    def _check_microphone(self) -> None:
        if not bool(self.config.get("pause_on_mic_active", True)):
            return
        in_use = is_microphone_in_use()
        if in_use:
            self._mic_release_timer.stop()
            self._mic_active = True
            if self.tts.state == "playing":
                self.tts.pause()
                self._paused_by_mic = True
                self._on_status_changed("Paused (Mic active)")
        elif self._mic_active and not self._mic_release_timer.isActive():
            self._mic_release_timer.start()

    def _release_mic_hold(self) -> None:
        self._mic_active = False
        self._paused_by_mic = False
        deferred = self._mic_deferred_reply
        self._mic_deferred_reply = None
        if deferred and bool(self.config.get("auto_speak", False)):
            if self.tts.state == "paused":
                self._reply_queue.clear()
            self._last_spoken_text = deferred
            self._speak_opts(deferred)
        elif self.tts.state == "paused":
            self._on_status_changed("Paused")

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

    cfg = load_config()
    if "--relaunch" in sys.argv:
        import time
        time.sleep(0.5)

    guard = SingleInstanceGuard()
    if guard.already_running:
        notify_existing_instance(int(cfg.get("local_port", 18765)))
        return 0

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "MadSoftware.MadTTSWidget"
        )
    except Exception:
        pass
    logger = _setup_logging(bool(cfg.get("debug_logging", False)))
    app = QApplication(sys.argv)
    app.setApplicationName("Mad TTS Widget")
    app.setWindowIcon(app_tray_icon())
    app.setQuitOnLastWindowClosed(False)
    ctrl = MadTTSController(logger=logger, guard=guard)

    _crash_shown = False

    def _handle_uncaught(exc_type, exc_val, exc_tb) -> None:
        nonlocal _crash_shown
        logger.critical("Uncaught exception", exc_info=(exc_type, exc_val, exc_tb))
        _path, summary, sanitized = record_crash(exc_type, exc_val, exc_tb)
        if _crash_shown:
            return
        _crash_shown = True
        try:
            if guard:
                guard.release()
            dlg = CrashReportDialog(summary, sanitized)
            dlg.exec()
        except Exception:
            pass
        ctrl.quit_app()

    def _thread_excepthook(args) -> None:
        logger.critical(
            "Uncaught thread exception",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )
        record_crash(args.exc_type, args.exc_value, args.exc_traceback)

    sys.excepthook = _handle_uncaught
    threading.excepthook = _thread_excepthook
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
