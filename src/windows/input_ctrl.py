"""Windows SendInput automation + Global Kill-Switch & User-Priority listener."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
import time
from typing import Callable

from pynput import keyboard, mouse


# Win32 SendInput structures
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

ULONG_PTR = ctypes.POINTER(ctypes.c_ulong)


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.wintypes.LONG),
        ("dy", ctypes.wintypes.LONG),
        ("mouseData", ctypes.wintypes.DWORD),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.wintypes.WORD),
        ("wScan", ctypes.wintypes.WORD),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.wintypes.DWORD), ("union", _INPUT_UNION)]


VK_MAP: dict[str, int] = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
}


class WindowsInputController:
    """Executes mouse & keyboard actions via native Win32 SendInput."""

    def __init__(self) -> None:
        self._agent_acting = False

    @property
    def is_agent_acting(self) -> bool:
        return self._agent_acting

    def _send_input(self, *inputs: INPUT) -> None:
        if sys.platform != "win32":
            return
        arr = (INPUT * len(inputs))(*inputs)
        ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def _to_absolute(self, x: int, y: int) -> tuple[int, int]:
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        ax = int(x * 65535 / max(1, sw - 1))
        ay = int(y * 65535 / max(1, sh - 1))
        return ax, ay

    def move_mouse(self, x: int, y: int) -> None:
        self._agent_acting = True
        try:
            ax, ay = self._to_absolute(x, y)
            inp = INPUT(
                type=INPUT_MOUSE,
                union=_INPUT_UNION(
                    mi=MOUSEINPUT(dx=ax, dy=ay, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, time=0)
                ),
            )
            self._send_input(inp)
            time.sleep(0.05)
        finally:
            self._agent_acting = False

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        self._agent_acting = True
        try:
            ax, ay = self._to_absolute(x, y)
            down_flag = MOUSEEVENTF_RIGHTDOWN if button == "right" else MOUSEEVENTF_LEFTDOWN
            up_flag = MOUSEEVENTF_RIGHTUP if button == "right" else MOUSEEVENTF_LEFTUP
            move = INPUT(
                type=INPUT_MOUSE,
                union=_INPUT_UNION(
                    mi=MOUSEINPUT(dx=ax, dy=ay, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, time=0)
                ),
            )
            self._send_input(move)
            time.sleep(0.04)

            clicks = 2 if double else 1
            for _ in range(clicks):
                down = INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=MOUSEINPUT(dwFlags=down_flag)))
                up = INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=MOUSEINPUT(dwFlags=up_flag)))
                self._send_input(down, up)
                time.sleep(0.05)
        finally:
            self._agent_acting = False

    def scroll(self, x: int, y: int, delta: int = -360) -> None:
        self._agent_acting = True
        try:
            self.move_mouse(x, y)
            inp = INPUT(
                type=INPUT_MOUSE,
                union=_INPUT_UNION(mi=MOUSEINPUT(mouseData=ctypes.wintypes.DWORD(delta & 0xFFFFFFFF), dwFlags=MOUSEEVENTF_WHEEL)),
            )
            self._send_input(inp)
        finally:
            self._agent_acting = False

    def type_text(self, text: str) -> None:
        """Type arbitrary Unicode text (safe for Gmail, Outlook, editors, etc.)."""
        self._agent_acting = True
        try:
            for ch in text:
                if ch == "\n":
                    self.press_key("enter")
                    continue
                code = ord(ch)
                down = INPUT(
                    type=INPUT_KEYBOARD,
                    union=_INPUT_UNION(ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE)),
                )
                up = INPUT(
                    type=INPUT_KEYBOARD,
                    union=_INPUT_UNION(ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)),
                )
                self._send_input(down, up)
                time.sleep(0.008)
        finally:
            self._agent_acting = False

    def press_key(self, combo: str) -> None:
        """Press a key or hotkey combo like 'ctrl+c', 'enter', 'alt+tab'."""
        self._agent_acting = True
        try:
            parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
            vks: list[int] = []
            for p in parts:
                if p in VK_MAP:
                    vks.append(VK_MAP[p])
                elif len(p) == 1:
                    vks.append(ord(p.upper()))
            for vk in vks:
                self._send_input(INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk))))
            time.sleep(0.03)
            for vk in reversed(vks):
                self._send_input(
                    INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=KEYEVENTF_KEYUP)))
                )
        finally:
            self._agent_acting = False


class SafetyInputMonitor:
    """Monitors Esc+Esc kill-switch, user priority (manual mouse/keys), and global hotkeys."""

    def __init__(
        self,
        controller: WindowsInputController,
        on_kill_switch: Callable[[], None],
        on_user_interrupt: Callable[[], None],
        on_summon: Callable[[], None] | None = None,
        on_ptt_press: Callable[[], None] | None = None,
        on_ptt_release: Callable[[], None] | None = None,
    ) -> None:
        self.controller = controller
        self.on_kill_switch = on_kill_switch
        self.on_user_interrupt = on_user_interrupt
        self.on_summon = on_summon
        self.on_ptt_press = on_ptt_press
        self.on_ptt_release = on_ptt_release

        self._last_esc_ts = 0.0
        self._pressed_keys: set[str] = set()
        self._ptt_active = False
        self._agent_busy = False
        self._kb_listener: keyboard.Listener | None = None
        self._mouse_listener: mouse.Listener | None = None

    def set_agent_busy(self, busy: bool) -> None:
        self._agent_busy = busy

    def start(self) -> None:
        self._kb_listener = keyboard.Listener(on_press=self._on_key_press, on_release=self._on_key_release)
        self._mouse_listener = mouse.Listener(on_move=self._on_mouse_move, on_click=self._on_mouse_click)
        self._kb_listener.daemon = True
        self._mouse_listener.daemon = True
        self._kb_listener.start()
        self._mouse_listener.start()

    def stop(self) -> None:
        if self._kb_listener:
            self._kb_listener.stop()
        if self._mouse_listener:
            self._mouse_listener.stop()

    @staticmethod
    def _norm_key(key: keyboard.Key | keyboard.KeyCode) -> str:
        if isinstance(key, keyboard.Key):
            name = key.name.lower()
            if name.startswith("ctrl"):
                return "ctrl"
            if name.startswith("alt"):
                return "alt"
            if name.startswith("shift"):
                return "shift"
            return name
        if key.char:
            return key.char.lower()
        return str(key).lower()

    def _on_key_press(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        k = self._norm_key(key)
        self._pressed_keys.add(k)

        # Instant Global Kill-Switch: double Esc within 450ms
        if k == "esc":
            now = time.monotonic()
            if now - self._last_esc_ts <= 0.45:
                self._last_esc_ts = 0.0
                self.on_kill_switch()
                return
            self._last_esc_ts = now

        # Global Summon Bar: Alt+Space
        if "alt" in self._pressed_keys and k == "space" and self.on_summon:
            self.on_summon()
            return

        # Push-to-Talk: Ctrl+Space
        if "ctrl" in self._pressed_keys and k == "space" and not self._ptt_active:
            self._ptt_active = True
            if self.on_ptt_press:
                self.on_ptt_press()
            return

        # User Priority: manual typing pauses agent
        if self._agent_busy and not self.controller.is_agent_acting and k not in ("ctrl", "alt", "shift", "esc"):
            self.on_user_interrupt()

    def _on_key_release(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        k = self._norm_key(key)
        self._pressed_keys.discard(k)
        if self._ptt_active and k in ("ctrl", "space"):
            self._ptt_active = False
            if self.on_ptt_release:
                self.on_ptt_release()

    def _on_mouse_move(self, _x: int, _y: int) -> None:
        if self._agent_busy and not self.controller.is_agent_acting:
            self.on_user_interrupt()

    def _on_mouse_click(self, _x: int, _y: int, _button: mouse.Button, pressed: bool) -> None:
        if pressed and self._agent_busy and not self.controller.is_agent_acting:
            self.on_user_interrupt()
