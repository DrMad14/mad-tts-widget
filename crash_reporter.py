"""Crash logging, faulthandler setup, and one-click recovery dialog for Mad TTS Widget."""

from __future__ import annotations

import faulthandler
import os
import platform
import re
import subprocess
import sys
import traceback
import urllib.parse
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from config_store import APP_VERSION, BASE_DIR, GITHUB_REPO
from icons import app_tray_icon

CRASH_LOG_FILE = BASE_DIR / "crash.log"
_FAULT_HANDLE = None
_USER_PATH_RE = re.compile(
    r"(?i)([A-Z]:(?:\\\\|\\|/)Users(?:\\\\|\\|/))([^\\/:*?\"<>|\r\n'\"]+)"
)


def enable_faulthandler() -> None:
    """Enable Python faulthandler into crash.log to capture native/Qt crashes."""
    global _FAULT_HANDLE
    try:
        CRASH_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        _FAULT_HANDLE = CRASH_LOG_FILE.open("a", encoding="utf-8", errors="replace")
        faulthandler.enable(file=_FAULT_HANDLE, all_threads=True)
    except Exception:
        pass


def sanitize_trace(text: str) -> str:
    """Mask local Windows usernames in paths before sharing crash reports."""
    if not text:
        return ""
    return _USER_PATH_RE.sub(r"\1<USER>", text)


def record_crash(exc_type, exc_val, exc_tb) -> tuple[Path, str, str]:
    """Append a timestamped crash report to crash.log and return (path, summary, sanitized_trace)."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    raw_tb = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))
    summary = f"{getattr(exc_type, '__name__', 'Error')}: {exc_val}"
    sanitized = sanitize_trace(raw_tb)
    entry = (
        f"\n{'=' * 64}\n"
        f"[{ts}] Mad TTS Widget v{APP_VERSION} ({platform.platform()})\n"
        f"{raw_tb}"
        f"{'=' * 64}\n"
    )
    try:
        CRASH_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with CRASH_LOG_FILE.open("a", encoding="utf-8", errors="replace") as f:
            f.write(entry)
    except Exception:
        pass
    return CRASH_LOG_FILE, summary, sanitized


def build_github_issue_url(
    repo: str, version: str, summary: str, trace_text: str
) -> str:
    """Build a pre-filled GitHub Issues URL with sanitized crash details."""
    clean_sum = sanitize_trace(summary).strip()[:120]
    title = f"[Crash v{version}] {clean_sum}"
    body_trace = sanitize_trace(trace_text).strip()
    if len(body_trace) > 1200:
        body_trace = body_trace[-1200:]
    body = (
        f"**App Version:** v{version}\n"
        f"**OS:** {platform.system()} {platform.release()}\n\n"
        f"**Summary:** {clean_sum}\n\n"
        f"**Traceback:**\n```text\n{body_trace}\n```\n"
    )
    params = urllib.parse.urlencode({"title": title, "body": body})
    return f"https://github.com/{repo}/issues/new?{params}"


def reopen_app_detached() -> None:
    """Launch a fresh Mad TTS Widget instance detached from the current process."""
    exe_file = BASE_DIR / "MadTTSWidget.exe"
    creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    if exe_file.exists():
        cmd = [str(exe_file), "--relaunch"]
    else:
        cmd = [sys.executable, str(BASE_DIR / "app.py"), "--relaunch"]
    subprocess.Popen(
        cmd,
        cwd=str(BASE_DIR),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
        close_fds=True,
    )


class CrashReportDialog(QDialog):
    """Dark Graphite+Blue recovery dialog shown when an unexpected crash occurs."""

    def __init__(self, summary: str, trace_text: str, parent=None) -> None:
        super().__init__(parent)
        self.summary = summary
        self.trace_text = sanitize_trace(trace_text)
        self.setWindowTitle(f"Mad TTS Widget Crashed (v{APP_VERSION})")
        self.setWindowIcon(app_tray_icon())
        self.setMinimumSize(520, 380)
        self.resize(560, 420)
        self.setStyleSheet(
            """
            QDialog { background-color: #14161A; color: #F1F5F9; }
            QLabel { color: #F1F5F9; font-family: "Segoe UI Variable", "Segoe UI", sans-serif; font-size: 12px; }
            QLabel#CrashTitle { font-size: 15px; font-weight: 700; color: #F87171; }
            QLabel#Muted { color: #94A3B8; font-size: 11px; }
            QPlainTextEdit {
                background-color: #0E1014; color: #CBD5E1;
                border: 1px solid #2D3440; border-radius: 8px;
                font-family: "Cascadia Mono", "Consolas", monospace; font-size: 11px;
                padding: 8px;
            }
            QPushButton {
                background-color: #1E222A; color: #E2E8F0;
                border: 1px solid #2D3440; border-radius: 8px;
                padding: 7px 14px; font-size: 12px; font-weight: 600;
            }
            QPushButton:hover { background-color: #282E38; border-color: #3E4859; }
            QPushButton#PrimaryBtn {
                background-color: #2563EB; color: #FFFFFF; border-color: #3B82F6;
            }
            QPushButton#PrimaryBtn:hover { background-color: #3B82F6; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel("Mad TTS Widget ran into an unexpected error")
        title.setObjectName("CrashTitle")
        root.addWidget(title)

        desc = QLabel(
            "A crash report has been saved to crash.log. You can reopen the app immediately "
            "or send the sanitized report to GitHub Issues."
        )
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        root.addWidget(desc)

        self.viewer = QPlainTextEdit()
        self.viewer.setReadOnly(True)
        self.viewer.setPlainText(self.trace_text or self.summary)
        root.addWidget(self.viewer, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.reopen_btn = QPushButton("Reopen App")
        self.reopen_btn.setObjectName("PrimaryBtn")
        self.reopen_btn.clicked.connect(self._on_reopen)

        self.issue_btn = QPushButton("Report on GitHub Issues")
        self.issue_btn.clicked.connect(self._on_report_github)

        self.copy_btn = QPushButton("Copy Report")
        self.copy_btn.clicked.connect(self._on_copy)

        self.log_btn = QPushButton("Open crash.log")
        self.log_btn.clicked.connect(self._on_open_log)

        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)

        btn_row.addWidget(self.reopen_btn)
        btn_row.addWidget(self.issue_btn)
        btn_row.addWidget(self.copy_btn)
        btn_row.addWidget(self.log_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.close_btn)
        root.addLayout(btn_row)

    def _on_reopen(self) -> None:
        reopen_app_detached()
        self.accept()

    def _on_report_github(self) -> None:
        url = build_github_issue_url(
            GITHUB_REPO, APP_VERSION, self.summary, self.trace_text
        )
        QDesktopServices.openUrl(QUrl(url))

    def _on_copy(self) -> None:
        cb = QApplication.clipboard()
        if cb:
            cb.setText(self.trace_text or self.summary)
            self.copy_btn.setText("Copied ✓")

    def _on_open_log(self) -> None:
        if not CRASH_LOG_FILE.exists():
            CRASH_LOG_FILE.write_text("", encoding="utf-8")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(CRASH_LOG_FILE)))
