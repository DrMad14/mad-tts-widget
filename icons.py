"""Crisp monochrome SVG icons and custom Mad TTS Widget M-waveform icon."""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVGS: dict[str, str] = {
    "play": '<path d="M7 5.5v13l10.5-6.5L7 5.5z" fill="{c}"/>',
    "pause": '<rect x="6.5" y="5.5" width="3.8" height="13" rx="1" fill="{c}"/><rect x="13.7" y="5.5" width="3.8" height="13" rx="1" fill="{c}"/>',
    "stop": '<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="{c}"/>',
    "prev": '<path d="M14.5 6.5L9 12l5.5 5.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    "next": '<path d="M9.5 6.5L15 12l-5.5 5.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    "chevron_up": '<path d="M6.5 14.5L12 9l5.5 5.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    "clipboard": '<rect x="6.5" y="5.5" width="11" height="14" rx="2" fill="none" stroke="{c}" stroke-width="1.8"/><path d="M9.5 5.5V4.5a1.5 1.5 0 0 1 1.5-1.5h2a1.5 1.5 0 0 1 1.5 1.5v1" fill="none" stroke="{c}" stroke-width="1.8"/><path d="M9.5 10.5h5M9.5 14h3.5" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>',
    "sliders": '<path d="M4 7h16M4 12h16M4 17h16" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/><circle cx="9" cy="7" r="2" fill="#14161A" stroke="{c}" stroke-width="1.8"/><circle cx="15" cy="12" r="2" fill="#14161A" stroke="{c}" stroke-width="1.8"/><circle cx="10" cy="17" r="2" fill="#14161A" stroke="{c}" stroke-width="1.8"/>',
    "minimize": '<path d="M6 15.5h12" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "grip": '<circle cx="9" cy="7" r="1.2" fill="{c}"/><circle cx="15" cy="7" r="1.2" fill="{c}"/><circle cx="9" cy="12" r="1.2" fill="{c}"/><circle cx="15" cy="12" r="1.2" fill="{c}"/><circle cx="9" cy="17" r="1.2" fill="{c}"/><circle cx="15" cy="17" r="1.2" fill="{c}"/>',
}

# Custom Mad TTS Widget badge: Graphite squircle + geometric "M" sculpted as a live audio waveform
_BRAND_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="mWaveGrad" x1="12" y1="16" x2="52" y2="48" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#60A5FA"/>
      <stop offset="55%" stop-color="#3B82F6"/>
      <stop offset="100%" stop-color="#2563EB"/>
    </linearGradient>
  </defs>
  <!-- Graphite squircle badge -->
  <rect x="3" y="3" width="58" height="58" rx="16" fill="#14161A" stroke="#2D3440" stroke-width="2.5"/>
  <!-- Subtle outer waveform flank bars -->
  <path d="M10.5 28v8M53.5 28v8" stroke="#3B82F6" stroke-opacity="0.55" stroke-width="3" stroke-linecap="round"/>
  <!-- Bold geometric M sculpted as an audio waveform pulse -->
  <path d="M17 44 L17 20 L25.5 34 L32 23.5 L38.5 34 L47 20 L47 44"
        fill="none" stroke="url(#mWaveGrad)" stroke-width="5.2"
        stroke-linecap="round" stroke-linejoin="round"/>
  <!-- Subtle center frequency dot -->
  <circle cx="32" cy="43.5" r="2.2" fill="#93C5FD"/>
</svg>
""".strip()


def svg_icon(name: str, color: str = "#E2E8F0", size: int = 16) -> QIcon:
    body = _SVGS[name].format(c=color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def _render_brand_pixmap(size: int) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(_BRAND_SVG.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return pm


def app_tray_icon() -> QIcon:
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_render_brand_pixmap(sz))
    return icon


def export_ico(ico_path: Path) -> None:
    """Write a multi-resolution Windows .ico file (PNG-encoded frames)."""
    sizes = (16, 32, 48, 64, 256)
    frames: list[tuple[int, bytes]] = []
    for sz in sizes:
        pm = _render_brand_pixmap(sz)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        buf.close()
        frames.append((sz, bytes(ba)))

    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    payload = bytearray()
    for sz, data in frames:
        dim = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        payload += data
        offset += len(data)

    ico_path.write_bytes(header + bytes(entries) + bytes(payload))
