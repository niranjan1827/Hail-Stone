"""Windows packaging & shortcut installer for Hailstone (The Right Thing Studio)."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def ensure_icons() -> Path:
    ico = ASSETS / "hailstone.ico"
    if not ico.exists():
        from scripts.generate_assets import generate_all

        generate_all(ASSETS)
    return ico


def create_windows_shortcut(lnk_path: Path, target_exe: str, arguments: str, icon_path: Path, work_dir: Path) -> None:
    """Create a .lnk shortcut via Windows Script Host (WScript.Shell)."""
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        f"$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{str(lnk_path)}'); "
        f"$s.TargetPath = '{target_exe}'; "
        f"$s.Arguments = '{arguments}'; "
        f"$s.WorkingDirectory = '{str(work_dir)}'; "
        f"$s.IconLocation = '{str(icon_path)},0'; "
        f"$s.Description = 'Hailstone Desktop AI Agent by The Right Thing Studio'; "
        f"$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)


def build_pyinstaller_exe(ico_path: Path) -> Path:
    """Bundle Hailstone into dist/Hailstone/Hailstone.exe using PyInstaller."""
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name",
        "Hailstone",
        "--icon",
        str(ico_path),
        "--add-data",
        f"{ASSETS};assets",
        str(ROOT / "src" / "main.py"),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    return ROOT / "dist" / "Hailstone" / "Hailstone.exe"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Hailstone & install Windows shortcuts")
    parser.add_argument("--bundle", action="store_true", help="Build standalone Hailstone.exe via PyInstaller")
    args = parser.parse_args()

    sys.path.insert(0, str(ROOT))
    ico_path = ensure_icons()

    if args.bundle:
        target_exe = str(build_pyinstaller_exe(ico_path))
        arguments = ""
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        target_exe = str(pythonw if pythonw.exists() else sys.executable)
        arguments = f'"{ROOT / "src" / "main.py"}"'

    desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop" / "Hailstone.lnk"
    start_menu = (
        Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Hailstone.lnk"
    )

    if sys.platform == "win32":
        create_windows_shortcut(desktop, target_exe, arguments, ico_path, ROOT)
        create_windows_shortcut(start_menu, target_exe, arguments, ico_path, ROOT)
        print(f"Created Desktop shortcut:    {desktop}")
        print(f"Created Start Menu shortcut: {start_menu}")
    else:
        print("Non-Windows OS detected; skipped .lnk shortcut creation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
