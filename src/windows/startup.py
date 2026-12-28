"""Windows Startup Registry integration (Launch on Windows startup -> tray)."""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "Hailstone"


def set_launch_on_startup(enabled: bool, executable_cmd: str | None = None) -> bool:
    """Register or remove Hailstone in HKCU Run key."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if not executable_cmd:
                    root = Path(__file__).resolve().parent.parent.parent
                    executable_cmd = f'"{sys.executable}" "{root / "src" / "main.py"}" --tray'
                winreg.SetValueEx(key, APP_VALUE_NAME, 0, winreg.REG_SZ, executable_cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
