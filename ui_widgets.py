"""Reusable custom Qt widgets for Mad TTS Widget (ToggleSwitch, PlayPauseButton, ScrubProgressBar)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QAbstractButton, QLabel, QPushButton, QVBoxLayout, QWidget


class ToggleSwitch(QAbstractButton):
    """Crisp 38x20px rounded pill toggle switch painted at HiDPI."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(38, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        checked = self.isChecked()
        hovered = self.underMouse()

        if checked:
            track_color = QColor("#3B82F6" if hovered else "#2563EB")
            border_color = QColor("#60A5FA")
            thumb_color = QColor("#FFFFFF")
            thumb_x = 20.0
        else:
            track_color = QColor("#282E38" if hovered else "#1E222A")
            border_color = QColor("#3E4859" if hovered else "#2D3440")
            thumb_color = QColor("#94A3B8")
            thumb_x = 3.0

        p.setBrush(track_color)
        p.setPen(border_color)
        p.drawRoundedRect(QRectF(0.5, 0.5, 37.0, 19.0), 9.5, 9.5)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(thumb_color)
        p.drawEllipse(QRectF(thumb_x, 3.0, 14.0, 14.0))
        p.end()


class PlayPauseButton(QPushButton):
    """Distinguishes single-click (Play/Pause) from double-click (Play Latest fresh)."""

    single_clicked = Signal()
    double_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(210)
        self._click_timer.timeout.connect(self.single_clicked.emit)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            if not self._click_timer.isActive():
                self._click_timer.start()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._click_timer.stop()
            self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)


class ScrubProgressBar(QWidget):
    """Bottom-edge progress line: 2px idle -> 5px + thumb on hover, click/drag to seek."""

    seek_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ratio = 0.0
        self._active = False
        self._hovered = False
        self._dragging = False
        self.setFixedHeight(10)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_progress(self, ratio: float, active: bool) -> None:
        self._ratio = max(0.0, min(1.0, float(ratio)))
        self._active = active
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if not self._dragging:
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._active:
            self._dragging = True
            self._emit_pos(event.position().x())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging and self._active:
            self._emit_pos(event.position().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging:
            self._dragging = False
            if self._active:
                self._emit_pos(event.position().x())
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _emit_pos(self, x: float) -> None:
        w = max(1.0, float(self.width()))
        ratio = max(0.0, min(0.999, x / w))
        self._ratio = ratio
        self.update()
        self.seek_requested.emit(ratio)

    def paintEvent(self, _event) -> None:
        if not self._active and not self._hovered:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        expanded = self._hovered or self._dragging
        bar_h = 5.0 if expanded else 2.0
        y = float(self.height()) - bar_h - 1.0

        # Track
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#262C36"))
        p.drawRoundedRect(QRectF(0.0, y, w, bar_h), bar_h / 2.0, bar_h / 2.0)

        # Fill
        fill_w = w * self._ratio
        if fill_w > 0.5:
            p.setBrush(QColor("#3B82F6"))
            p.drawRoundedRect(QRectF(0.0, y, fill_w, bar_h), bar_h / 2.0, bar_h / 2.0)

        # Scrub thumb when hovered/dragging
        if expanded and self._active:
            cx = max(4.5, min(w - 4.5, fill_w))
            cy = y + bar_h / 2.0
            p.setBrush(QColor("#F8FAFC"))
            p.setPen(QColor("#3B82F6"))
            p.drawEllipse(QRectF(cx - 4.5, cy - 4.5, 9.0, 9.0))
        p.end()


class MiniToast(QWidget):
    """1.5s compact Graphite+Blue toast anchored cleanly above the active widget."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel("")
        self.label.setStyleSheet(
            "background-color: #14161A; color: #F1F5F9; "
            "border: 1px solid #3B82F6; border-radius: 9px; "
            'padding: 5px 10px; font-family: "Segoe UI Variable", "Segoe UI", sans-serif; '
            "font-size: 11px; font-weight: 500;"
        )
        layout.addWidget(self.label)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, anchor: QWidget | None, duration_ms: int = 1500) -> None:
        self.label.setText(text)
        self.adjustSize()
        if anchor is not None and anchor.isVisible():
            geo = anchor.frameGeometry()
            screen = (
                QGuiApplication.screenAt(geo.center())
                or QGuiApplication.primaryScreen()
            )
            x = geo.center().x() - self.width() // 2
            y = geo.top() - self.height() - 8
            if screen:
                avail = screen.availableGeometry()
                x = max(avail.left() + 8, min(x, avail.right() - self.width() - 8))
                if y < avail.top() + 6:
                    y = geo.bottom() + 8
            self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start(duration_ms)

