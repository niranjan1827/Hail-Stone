"""Full-screen transparent click-through Coach Mode overlay."""

from __future__ import annotations

import ctypes
import sys
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget


_GWL_EXSTYLE = -20
_WS_EX_LAYERED = 0x00080000
_WS_EX_TRANSPARENT = 0x00000020


class CoachOverlay(QWidget):
    """Click-through transparent overlay drawing glowing ice-blue guidance."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._annotations: list[dict[str, Any]] = []
        self._clear_timer = QTimer(self)
        self._clear_timer.setSingleShot(True)
        self._clear_timer.timeout.connect(self.clear_annotations)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                user32 = ctypes.windll.user32
                ex_style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
                user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, ex_style | _WS_EX_LAYERED | _WS_EX_TRANSPARENT)
            except Exception:
                pass

    def show_annotations(self, annotations: list[dict[str, Any]], duration_ms: int = 9000) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())
        self._annotations = annotations
        self.show()
        self.update()
        self._clear_timer.start(duration_ms)

    def clear_annotations(self) -> None:
        self._annotations = []
        self.hide()
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        if not self._annotations:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        font = QFont("Segoe UI", 11, QFont.Weight.Bold)
        p.setFont(font)

        for ann in self._annotations:
            atype = ann.get("type", "circle")
            x = int(ann.get("x", 0))
            y = int(ann.get("y", 0))
            w = max(28, int(ann.get("width", 56)))
            h = max(28, int(ann.get("height", 56)))
            label = str(ann.get("label", "")).strip()

            # Soft outer glow
            p.setPen(QPen(QColor(56, 189, 248, 90), 8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if atype == "box":
                p.drawRoundedRect(QRectF(x, y, w, h), 10, 10)
            else:
                r = max(w, h) / 2.0
                p.drawEllipse(QPointF(x, y), r, r)

            # Crisp electric ice-blue stroke
            p.setPen(QPen(QColor(125, 211, 252, 240), 2.8))
            if atype == "box":
                p.drawRoundedRect(QRectF(x, y, w, h), 10, 10)
                anchor_x, anchor_y = x, max(28, y - 34)
            elif atype == "arrow":
                p.drawLine(QPointF(x - 45, y - 45), QPointF(x, y))
                p.drawLine(QPointF(x - 14, y - 4), QPointF(x, y))
                p.drawLine(QPointF(x - 4, y - 14), QPointF(x, y))
                anchor_x, anchor_y = max(12, x - 60), max(28, y - 75)
            else:
                r = max(w, h) / 2.0
                p.drawEllipse(QPointF(x, y), r, r)
                anchor_x, anchor_y = max(12, int(x - r)), max(28, int(y - r - 34))

            if label:
                metrics = p.fontMetrics()
                tw = metrics.horizontalAdvance(label) + 20
                th = 28
                pill = QRectF(anchor_x, anchor_y, tw, th)
                p.setPen(QPen(QColor(56, 189, 248, 220), 1.5))
                p.setBrush(QColor(9, 17, 36, 232))
                p.drawRoundedRect(pill, 8, 8)
                p.setPen(QColor("#E0F2FE"))
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)
