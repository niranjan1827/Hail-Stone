"""Offline self-playtest runner for Hailstone (zero network calls)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from src.agent.planner import HailstoneAgent
from src.agent.providers import test_connection
from src.config import HailstoneConfig
from src.ui.overlay import CoachOverlay
from src.ui.settings_drawer import SettingsDrawer
from src.ui.setup_dialog import SetupDialog


class _MockInputController:
    """Records input actions without moving the real cursor."""

    def __init__(self) -> None:
        self.is_agent_acting = False
        self.recorded: list[str] = []

    def move_mouse(self, x: int, y: int) -> None:
        self.recorded.append(f"move({x},{y})")

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        self.recorded.append(f"click({x},{y},{button},double={double})")

    def scroll(self, x: int, y: int, delta: int = -360) -> None:
        self.recorded.append(f"scroll({x},{y},{delta})")

    def type_text(self, text: str) -> None:
        self.recorded.append(f"type({text})")

    def press_key(self, combo: str) -> None:
        self.recorded.append(f"press_key({combo})")


def run_offline_playtest() -> dict[str, object]:
    """Exercise Setup, Coach Overlay, Action Mode, Action Log, and Risky Approval offline."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. First-Run BYOK Setup + demo-mock check
    cfg = HailstoneConfig(provider="demo-mock", theme="glass_obsidian")
    ok, msg = test_connection(cfg.provider, "", cfg.ollama_url)
    assert ok, f"demo-mock connection failed: {msg}"

    setup_dlg = SetupDialog(cfg)
    assert setup_dlg.provider_combo.count() >= 5

    # 2. Coach Mode Overlay (verify WA_TransparentForMouseEvents fix)
    overlay = CoachOverlay()
    coach_received: list[list[dict]] = []
    states: list[tuple[str, str]] = []
    logs = []

    drawer = SettingsDrawer(cfg)
    drawer._set_theme("glass_white")
    assert cfg.theme == "glass_white"
    drawer._set_theme("glass_obsidian")
    assert cfg.theme == "glass_obsidian"

    ctrl = _MockInputController()
    approval_decisions = [True, False]  # 1st risky prompt approved, 2nd cancelled
    approval_prompts: list[tuple[str, str]] = []

    def _mock_approval(atype: str, detail: str) -> bool:
        approval_prompts.append((atype, detail))
        return approval_decisions.pop(0) if approval_decisions else False

    agent = HailstoneAgent(
        cfg=cfg,
        controller=ctrl,  # type: ignore[arg-type]
        on_state=lambda s, m: states.append((s, m)),
        on_metrics=lambda _met: None,
        on_coach_annotations=lambda ann: (coach_received.append(ann), overlay.show_annotations(ann, 200)),
        on_log=lambda entry: (logs.append(entry), drawer.append_log(entry)),
        request_approval=_mock_approval,
    )

    def _wait_agent() -> None:
        deadline = time.monotonic() + 8.0
        while agent.is_running and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.02)
        app.processEvents()

    # 3. Coach Mode playtest
    cfg.agent_mode = "coach"
    agent.run_command("Show me where to click")
    _wait_agent()
    assert len(coach_received) >= 1, "Expected Coach Mode annotations"
    assert len(ctrl.recorded) == 0, "Coach Mode must never move mouse or type"

    # 4. Safe Action Mode playtest
    cfg.agent_mode = "action"
    agent.run_command("Type greeting in editor")
    _wait_agent()
    assert any(r.startswith("click(") for r in ctrl.recorded)
    assert any(r.startswith("type(") for r in ctrl.recorded)

    # 5. Risky Action Approval (Approved)
    agent.run_command("Send this email now")
    _wait_agent()
    assert len(approval_prompts) == 1
    assert any(r == "press_key(ctrl+enter)" for r in ctrl.recorded)

    # 6. Risky Action Approval (Cancelled)
    agent.run_command("Delete old draft")
    _wait_agent()
    assert len(approval_prompts) == 2
    assert any(e.status == "cancelled" for e in logs)
    assert drawer.log_list.count() == len(logs)

    overlay.close()
    drawer.close()
    setup_dlg.close()

    return {
        "coach_annotations": len(coach_received),
        "actions_executed": len(ctrl.recorded),
        "approvals_prompted": len(approval_prompts),
        "log_entries": len(logs),
    }


if __name__ == "__main__":
    summary = run_offline_playtest()
    print("OFFLINE_PLAYTEST_OK", summary)
