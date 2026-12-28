"""Two-Way Jarvis Voice (TTS) using native Windows SpeechSynthesizer."""

from __future__ import annotations

import subprocess
import sys
import threading


class JarvisTTS:
    """Non-blocking Windows SAPI5 text-to-speech engine."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()

    def stop(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except Exception:
                    pass
            self._proc = None

    def speak(self, text: str) -> None:
        """Speak concise text aloud asynchronously on Windows."""
        cleaned = " ".join(text.strip().split())
        if not cleaned or sys.platform != "win32":
            return
        self.stop()
        # Escape single quotes for PowerShell single-quoted string
        safe = cleaned[:360].replace("'", "''")
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = 1; "
            f"$s.Speak('{safe}')"
        )
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with self._lock:
            try:
                self._proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                )
            except Exception:
                self._proc = None
