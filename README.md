# Hailstone

**A lightweight, Windows-first open-source desktop AI computer-use agent by The Right Thing Studio.**

Hailstone combines real-time screen understanding, voice and text commands, a click-through visual Coach overlay, and native Windows automation inside a compact glassmorphic command bar—with zero subscription lock-in.

---

## v0.1.0 Highlights

- **Windows-First Computer-Use Agent**: Native Win32 `SendInput` automation (clicks, scrolls, hotkeys, and Unicode typing) alongside DPI-aware `mss` screen capture and a system tray launcher.
- **BYOK (Bring Your Own Key) Architecture**: Connect your preferred cloud or local vision-language endpoint in the First-Run Setup or Settings drawer. Credentials are stored strictly locally on your machine and excluded from version control.
- **Offline `demo-mock` Playtesting**: Launches out of the box with no API key required so you can test Coach Mode, Action Mode, theme switching, and safety confirmations completely offline.
- **Dual Glassmorphic Themes (`Glass-Obsidian` & `Glass-White`)**: Switch instantly between dark frosted obsidian and light frosted ice-white surfaces with electric ice-blue accents and an animated 6-state ice-crystal status button.
- **WASAPI Mic Tuning**: Low-latency Windows WASAPI audio capture with a device picker, 80 Hz high-pass noise suppression and noise gate, Voice Activity Detection (VAD), a live audio level meter, a **Test Mic** check, and Push-to-Talk (`Ctrl+Space`).
- **Jarvis TTS**: Optional two-way voice toggle that speaks concise status updates and replies aloud using built-in Windows speech synthesis.
- **Coach Mode Overlay**: Full-screen, click-through transparent overlay (`WA_TransparentForMouseEvents` + Win32 `WS_EX_TRANSPARENT`) that draws glowing ice-blue circles, bounding boxes, directional arrows, and callout notes without blocking your mouse.
- **Screen Privacy Blur**: Automatically blurs or blacks out custom screen regions and windows matching sensitive title keywords before any screenshot is processed.

---

## Quick Start

### Option 1: Prebuilt Windows Release (Recommended)
Download the zipped Windows build (`Hailstone-v0.1.0-win64.zip`) from **GitHub Releases (`v0.1.0`)**, extract it, and run `Hailstone.exe`.

### Option 2: Run from Source (Windows)
Requires Python 3.11+ (3.12 recommended) and [`uv`](https://docs.astral.sh/uv/):

```powershell
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\generate_assets.py
.\.venv\Scripts\python.exe -m src.main
```

To create Windows Desktop and Start Menu shortcuts (and optionally bundle a standalone `.exe`):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
# Add -Bundle to build dist\Hailstone\Hailstone.exe
```

To run the automated test suite and offline self-playtest:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts\playtest_offline.py
```

---

## Safety & Control

- **Command-First Only**: Hailstone never moves the cursor, clicks, or types unless you explicitly submit a voice or text command.
- **Risky Action Confirmation**: Pauses with an **Approve / Cancel** confirmation dialog before sending messages, submitting forms, deleting files, or running sensitive commands.
- **Instant Global Kill-Switch**: Press `Esc` twice (`Esc+Esc`) at any time to abort active tasks and stop speech output.
- **User Priority**: Manual mouse movement or keyboard typing immediately pauses the agent.
- **Action History Log**: Collapsible timestamped feed in **Settings & Safety** with a **Pause & Inspect** control.

---

## Windows Notes

- **Elevated Windows (UIPI)**: Windows security prevents non-elevated processes from sending input to Administrator windows unless Hailstone is launched with matching elevation.
- **Fast vs. Smart Model Switching**: Toggle between fast/low-cost and complex-reasoning model tiers in one click from **Settings & Safety**.

---

## License

MIT License — Copyright (c) 2026 **The Right Thing Studio**. See [LICENSE](LICENSE).
