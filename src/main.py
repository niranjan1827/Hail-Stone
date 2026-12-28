"""Hailstone desktop entry point — The Right Thing Studio."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtWidgets import QApplication

from src.config import load_config
from src.ui.command_bar import CommandBar
from src.ui.setup_dialog import SetupDialog
from src.ui.styles import get_app_icon
from src.windows.screen import enable_dpi_awareness


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hailstone — Windows AI Computer-Use Agent")
    parser.add_argument("--tray", action="store_true", help="Start minimized to system tray")
    parser.add_argument("--setup", action="store_true", help="Force open First-Run API setup")
    args = parser.parse_args(argv)

    enable_dpi_awareness()
    app = QApplication(sys.argv)
    app.setApplicationName("Hailstone")
    app.setOrganizationName("The Right Thing Studio")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(get_app_icon())

    cfg = load_config()
    if args.setup:
        dlg = SetupDialog(cfg)
        if dlg.exec() == 0:
            return 0
    elif not cfg.first_run_complete and not cfg.active_api_key() and cfg.provider != "ollama":
        # Launch immediately in zero-key demo-mock playtest mode; BYOK setup remains 1 click away
        cfg.provider = "demo-mock"

    bar = CommandBar(cfg, start_minimized=args.tray)
    _ = bar  # keep reference alive
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
