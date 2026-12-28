"""Dual Glassmorphic Themes (Glass-Obsidian & Glass-White) + IceCrystalButton."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget


ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "assets"


def get_app_icon() -> QIcon:
    """Load the Hailstone blue ice-crystal icon."""
    ico = ASSETS_DIR / "hailstone.ico"
    png = ASSETS_DIR / "hailstone.png"
    if ico.exists():
        return QIcon(str(ico))
    if png.exists():
        return QIcon(str(png))
    return QIcon()


def get_glass_qss(theme: str = "glass_obsidian") -> str:
    """Return true glassmorphic QSS for 'glass_obsidian' or 'glass_white'."""
    if theme == "glass_white":
        return """
QWidget {
    color: #0F172A;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QDialog, QFrame#GlassPanel {
    background-color: rgba(248, 250, 252, 224);
    border: 1.5px solid rgba(56, 189, 248, 0.55);
    border-radius: 18px;
}
QLineEdit, QComboBox {
    background-color: rgba(255, 255, 255, 210);
    border: 1px solid rgba(14, 165, 233, 0.35);
    border-radius: 10px;
    padding: 7px 11px;
    color: #0F172A;
    selection-background-color: #38BDF8;
}
QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #0284C7;
}
QPushButton {
    background-color: rgba(224, 242, 254, 190);
    border: 1px solid rgba(56, 189, 248, 0.45);
    border-radius: 10px;
    padding: 7px 14px;
    color: #0C4A6E;
    font-weight: 600;
}
QPushButton:hover {
    background-color: rgba(186, 230, 253, 230);
    border: 1px solid #0284C7;
}
QPushButton#PrimaryBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0284C7, stop:1 #38BDF8);
    border: 1px solid #0369A1;
    color: #FFFFFF;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #0EA5E9;
}
QPushButton#DangerBtn {
    background-color: rgba(254, 226, 226, 220);
    border: 1px solid rgba(239, 68, 68, 0.55);
    color: #991B1B;
}
QPushButton#DangerBtn:hover {
    background-color: rgba(254, 202, 202, 245);
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid rgba(2, 132, 199, 0.55);
    background: rgba(255, 255, 255, 230);
}
QCheckBox::indicator:checked {
    background: #0284C7;
    border-color: #0369A1;
}
QProgressBar {
    background-color: rgba(226, 232, 240, 220);
    border: 1px solid rgba(56, 189, 248, 0.45);
    border-radius: 6px;
    height: 10px;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #38BDF8);
    border-radius: 5px;
}
QListWidget {
    background-color: rgba(255, 255, 255, 205);
    border: 1px solid rgba(56, 189, 248, 0.35);
    border-radius: 10px;
    padding: 4px;
    color: #0F172A;
}
"""

    return """
QWidget {
    color: #E2E8F0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QDialog, QFrame#GlassPanel {
    background-color: rgba(10, 16, 32, 214);
    border: 1.5px solid rgba(125, 211, 252, 0.38);
    border-radius: 18px;
}
QLineEdit, QComboBox {
    background-color: rgba(15, 23, 42, 195);
    border: 1px solid rgba(125, 211, 252, 0.28);
    border-radius: 10px;
    padding: 7px 11px;
    color: #F8FAFC;
    selection-background-color: #0284C7;
}
QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #38BDF8;
}
QPushButton {
    background-color: rgba(30, 41, 59, 175);
    border: 1px solid rgba(125, 211, 252, 0.28);
    border-radius: 10px;
    padding: 7px 14px;
    color: #E0F2FE;
    font-weight: 600;
}
QPushButton:hover {
    background-color: rgba(56, 189, 248, 0.24);
    border: 1px solid #7DD3FC;
}
QPushButton#PrimaryBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0284C7, stop:1 #38BDF8);
    border: 1px solid #BAE6FD;
    color: #082F49;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #7DD3FC;
}
QPushButton#DangerBtn {
    background-color: rgba(127, 29, 29, 185);
    border: 1px solid rgba(248, 113, 113, 0.55);
    color: #FEE2E2;
}
QPushButton#DangerBtn:hover {
    background-color: rgba(185, 28, 28, 225);
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid rgba(125, 211, 252, 0.45);
    background: rgba(15, 23, 42, 210);
}
QCheckBox::indicator:checked {
    background: #38BDF8;
    border-color: #E0F2FE;
}
QProgressBar {
    background-color: rgba(15, 23, 42, 200);
    border: 1px solid rgba(125, 211, 252, 0.25);
    border-radius: 6px;
    height: 10px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #7DD3FC);
    border-radius: 5px;
}
QListWidget {
    background-color: rgba(9, 17, 36, 195);
    border: 1px solid rgba(125, 211, 252, 0.22);
    border-radius: 10px;
    padding: 4px;
}
"""


GLASS_QSS = get_glass_qss("glass_obsidian")


class IceCrystalButton(QWidget):
    """Animated blue ice-crystal status button with 6 live visual states."""

    clicked = Signal()

    def __init__(self, size: int = 40, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._state = "idle"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_state(self, state: str) -> None:
        self._state = state
        self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.08) % (math.tau * 10)
        self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.8)

        if self._state == "listening":
            ring_r = w * (0.40 + 0.07 * pulse)
            p.setPen(QPen(QColor(56, 189, 248, int(130 + 110 * pulse)), 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)
        elif self._state == "waiting_approval":
            p.setPen(QPen(QColor(251, 191, 36, int(150 + 100 * pulse)), 2.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), w * 0.44, w * 0.44)
        elif self._state == "error":
            p.setPen(QPen(QColor(248, 113, 113, 230), 2.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), w * 0.44, w * 0.44)
        else:
            glow_alpha = 140 if self._state == "acting" else int(65 + 35 * pulse)
            grad = QRadialGradient(cx, cy, w * 0.48)
            grad.setColorAt(0.0, QColor(56, 189, 248, glow_alpha))
            grad.setColorAt(1.0, QColor(56, 189, 248, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QPointF(cx, cy), w * 0.48, w * 0.48)

        p.save()
        p.translate(cx, cy)
        if self._state == "thinking":
            p.rotate((self._phase * 22.0) % 360.0)

        r = w * 0.34
        pts = [
            QPointF(r * math.cos(math.radians(-90 + i * 60)), r * math.sin(math.radians(-90 + i * 60)))
            for i in range(6)
        ]
        edge_color = QColor("#E0F2FE") if self._state == "acting" else QColor("#7DD3FC")
        if self._state == "waiting_approval":
            edge_color = QColor("#FCD34D")
        elif self._state == "error":
            edge_color = QColor("#FCA5A5")

        p.setPen(QPen(edge_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(9, 17, 36, 240))
        p.drawPolygon(QPolygonF(pts))

        p.setPen(QPen(QColor(125, 211, 252, 160), 1.0))
        for i in range(3):
            p.drawLine(pts[i], pts[i + 3])

        dc = r * 0.45
        diamond = QPolygonF([QPointF(0, -dc), QPointF(dc * 0.78, 0), QPointF(0, dc), QPointF(-dc * 0.78, 0)])
        core_col = QColor("#38BDF8") if self._state != "waiting_approval" else QColor("#F59E0B")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(core_col)
        p.drawPolygon(diamond)
        p.restore()
