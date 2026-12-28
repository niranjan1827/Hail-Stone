"""Fast Windows screen capture with DPI awareness and Screen Privacy Blur."""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import io
import sys
from dataclasses import dataclass
from typing import Any

import mss
from PIL import Image, ImageDraw, ImageFilter


def enable_dpi_awareness() -> None:
    """Ensure per-monitor DPI awareness on Windows so coordinates match pixels."""
    if sys.platform != "win32":
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


@dataclass
class WindowRect:
    title: str
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)


def list_visible_windows() -> list[WindowRect]:
    """Enumerate visible top-level Windows app rectangles for Privacy Blur."""
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    results: list[WindowRect] = []

    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title:
            return True
        rect = ctypes.wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            if rect.right - rect.left > 40 and rect.bottom - rect.top > 40:
                results.append(WindowRect(title, rect.left, rect.top, rect.right, rect.bottom))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return results


def apply_privacy_masks(
    img: Image.Image,
    regions: list[dict[str, Any]],
    window_keywords: list[str],
    monitor_left: int = 0,
    monitor_top: int = 0,
) -> Image.Image:
    """Blur or blackout user-configured screen regions and matching sensitive windows."""
    masked = img.copy()
    w, h = masked.size

    def _mask_box(x1: int, y1: int, x2: int, y2: int, mode: str = "blur") -> None:
        cx1 = max(0, min(w, x1 - monitor_left))
        cy1 = max(0, min(h, y1 - monitor_top))
        cx2 = max(0, min(w, x2 - monitor_left))
        cy2 = max(0, min(h, y2 - monitor_top))
        if cx2 <= cx1 or cy2 <= cy1:
            return
        if mode == "blackout":
            draw = ImageDraw.Draw(masked)
            draw.rectangle([cx1, cy1, cx2, cy2], fill=(6, 10, 20))
        else:
            crop = masked.crop((cx1, cy1, cx2, cy2))
            blurred = crop.filter(ImageFilter.GaussianBlur(radius=22))
            masked.paste(blurred, (cx1, cy1))

    for reg in regions:
        if not reg.get("enabled", True):
            continue
        rx = int(reg.get("x", 0))
        ry = int(reg.get("y", 0))
        rw = int(reg.get("width", 0))
        rh = int(reg.get("height", 0))
        _mask_box(rx, ry, rx + rw, ry + rh, reg.get("mode", "blur"))

    lowered = [kw.lower() for kw in window_keywords if kw.strip()]
    if lowered:
        for win in list_visible_windows():
            t = win.title.lower()
            if any(kw in t for kw in lowered):
                _mask_box(win.left, win.top, win.right, win.bottom, "blur")

    return masked


def capture_screen_base64(
    monitor_index: int = 1,
    max_width: int = 1440,
    jpeg_quality: int = 78,
    privacy_blur_enabled: bool = False,
    privacy_regions: list[dict[str, Any]] | None = None,
    privacy_keywords: list[str] | None = None,
) -> tuple[str, int, int, int, int]:
    """Capture primary monitor, apply privacy masks, compress to JPEG base64.

    Returns (b64_jpeg, screen_width, screen_height, sent_width, sent_height).
    """
    with mss.mss() as sct:
        monitors = sct.monitors
        idx = monitor_index if monitor_index < len(monitors) else 1
        mon = monitors[idx]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    screen_w, screen_h = img.size
    if privacy_blur_enabled:
        img = apply_privacy_masks(
            img,
            privacy_regions or [],
            privacy_keywords or [],
            monitor_left=mon["left"],
            monitor_top=mon["top"],
        )

    if screen_w > max_width:
        scale = max_width / float(screen_w)
        new_h = max(1, int(screen_h * scale))
        img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)

    sent_w, sent_h = img.size
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return b64, screen_w, screen_h, sent_w, sent_h
