"""Real-time Vision-Action & Coach-Mode planner with strict safety gates."""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from src.agent.providers import call_vision_model
from src.config import HailstoneConfig, estimate_cost_usd
from src.windows.input_ctrl import WindowsInputController
from src.windows.screen import capture_screen_base64


SYSTEM_PROMPT_TEMPLATE = """You are Hailstone, a fast, precise Windows desktop AI assistant built by The Right Thing Studio.
You see the user's Windows screen at resolution {sent_w}x{sent_h} (physical screen {screen_w}x{screen_h}).
Current mode: {mode_label}.

Return ONLY valid JSON with this exact schema:
{{
  "thought": "brief reasoning",
  "speak": "concise 1-sentence status or answer for the user",
  "done": true or false,
  "coach_annotations": [
    {{"type": "circle" | "box" | "arrow", "x": int, "y": int, "width": int, "height": int, "label": "short callout"}}
  ],
  "actions": [
    {{
      "type": "click" | "double_click" | "right_click" | "move" | "scroll" | "type" | "press_key" | "wait",
      "x": int,
      "y": int,
      "text": "for type action",
      "key": "for press_key e.g. enter, ctrl+enter, alt+tab",
      "delta": -360,
      "risky": true or false,
      "risky_reason": "why confirmation is required if risky"
    }}
  ]
}}

Rules:
- Coordinates (x, y, width, height) MUST be in the {sent_w}x{sent_h} screenshot space.
- If mode is COACH: leave "actions" empty [] and populate "coach_annotations" to guide the user visually.
- If mode is ACTION: provide the exact next 1-3 UI actions needed (clicking, typing into Gmail/Outlook/apps, scrolling, pressing keys). Set "done": true once the user's goal is complete.
- Mark "risky": true for sending emails, submitting forms, deleting files, or running shell/system commands.
"""

RISKY_TEXT_PATTERN = re.compile(
    r"\b(send|submit|delete|remove|erase|format|purchase|checkout|pay|rm\s+-|del\s+/|shutdown)\b",
    re.IGNORECASE,
)


@dataclass
class ActionLogEntry:
    timestamp: str
    action_type: str
    detail: str
    status: str  # "ok" | "coach" | "paused" | "cancelled" | "error"
    risky: bool = False


@dataclass
class SessionMetrics:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    history: list[ActionLogEntry] = field(default_factory=list)


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Parse JSON even if wrapped in markdown code fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def is_action_risky(action: dict[str, Any]) -> tuple[bool, str]:
    """Combine model risky flag with local safety heuristics."""
    if action.get("risky"):
        return True, str(action.get("risky_reason") or "Potentially irreversible action")
    atype = str(action.get("type", ""))
    text = str(action.get("text", ""))
    key = str(action.get("key", "")).lower()
    if atype == "press_key" and key in ("ctrl+enter", "alt+f4"):
        return True, f"Shortcut '{key}' may send a message or close an app"
    if atype == "type" and RISKY_TEXT_PATTERN.search(text):
        return True, f"Typing sensitive command or confirmation text: '{text[:40]}'"
    return False, ""


class HailstoneAgent:
    """Executes command-first Vision-Action / Coach-Mode loops asynchronously."""

    def __init__(
        self,
        cfg: HailstoneConfig,
        controller: WindowsInputController,
        on_state: Callable[[str, str], None],
        on_metrics: Callable[[SessionMetrics], None],
        on_coach_annotations: Callable[[list[dict[str, Any]]], None],
        on_log: Callable[[ActionLogEntry], None],
        request_approval: Callable[[str, str], bool],
        on_speak: Callable[[str], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.controller = controller
        self.on_state = on_state
        self.on_metrics = on_metrics
        self.on_coach_annotations = on_coach_annotations
        self.on_log = on_log
        self.request_approval = request_approval
        self.on_speak = on_speak

        self.metrics = SessionMetrics()
        self._abort_event = threading.Event()
        self._pause_event = threading.Event()
        self._running = False
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    def abort(self) -> None:
        """Instant Kill-Switch: abort any active task immediately."""
        self._abort_event.set()
        self._pause_event.clear()

    def pause(self, reason: str = "Paused by user") -> None:
        if self._running:
            self._pause_event.set()
            self.on_state("idle", reason)
            self._record_log("pause", reason, "paused")

    def resume(self) -> None:
        self._pause_event.clear()

    def run_command(self, user_command: str) -> None:
        """Start a command-first agent run in a background thread."""
        cmd = user_command.strip()
        if not cmd:
            return
        if self._running:
            self.abort()
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)

        self._abort_event.clear()
        self._pause_event.clear()
        self._thread = threading.Thread(target=self._run_loop, args=(cmd,), daemon=True)
        self._thread.start()

    def _record_log(self, action_type: str, detail: str, status: str, risky: bool = False) -> None:
        entry = ActionLogEntry(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            action_type=action_type,
            detail=detail,
            status=status,
            risky=risky,
        )
        self.metrics.history.append(entry)
        self.on_log(entry)

    def _run_loop(self, user_command: str) -> None:
        self._running = True
        max_steps = 1 if self.cfg.agent_mode == "coach" else 8
        history_notes: list[str] = []

        try:
            for step in range(1, max_steps + 1):
                if self._abort_event.is_set():
                    self.on_state("idle", "Aborted")
                    return

                while self._pause_event.is_set():
                    if self._abort_event.is_set():
                        self.on_state("idle", "Aborted")
                        return
                    time.sleep(0.1)

                self.on_state("thinking", f"Analyzing screen (step {step})...")
                b64, screen_w, screen_h, sent_w, sent_h = capture_screen_base64(
                    privacy_blur_enabled=self.cfg.privacy_blur_enabled,
                    privacy_regions=self.cfg.privacy_regions,
                    privacy_keywords=self.cfg.privacy_window_keywords,
                )

                mode_label = "COACH (overlay only, no mouse/keyboard)" if self.cfg.agent_mode == "coach" else "ACTION (can click, scroll, type)"
                sys_prompt = SYSTEM_PROMPT_TEMPLATE.format(
                    sent_w=sent_w,
                    sent_h=sent_h,
                    screen_w=screen_w,
                    screen_h=screen_h,
                    mode_label=mode_label,
                )
                step_context = f"User command: {user_command}"
                if history_notes:
                    step_context += "\nPrevious steps completed:\n- " + "\n- ".join(history_notes[-5:])

                resp = call_vision_model(self.cfg, sys_prompt, step_context, b64)
                self.metrics.input_tokens += resp.input_tokens
                self.metrics.output_tokens += resp.output_tokens
                self.metrics.cost_usd += estimate_cost_usd(resp.model, resp.input_tokens, resp.output_tokens)
                self.on_metrics(self.metrics)

                payload = extract_json_payload(resp.text)
                speak_text = str(payload.get("speak") or "").strip()
                if speak_text and self.on_speak and self.cfg.tts_enabled:
                    self.on_speak(speak_text)

                scale_x = screen_w / float(max(1, sent_w))
                scale_y = screen_h / float(max(1, sent_h))

                # Coach mode annotations
                raw_ann = payload.get("coach_annotations") or []
                scaled_ann = []
                for a in raw_ann:
                    scaled_ann.append(
                        {
                            "type": a.get("type", "circle"),
                            "x": int(a.get("x", 0) * scale_x),
                            "y": int(a.get("y", 0) * scale_y),
                            "width": int(a.get("width", 60) * scale_x),
                            "height": int(a.get("height", 60) * scale_y),
                            "label": str(a.get("label", "")),
                        }
                    )
                if scaled_ann:
                    self.on_coach_annotations(scaled_ann)
                    self._record_log("coach", f"Drew {len(scaled_ann)} screen hint(s)", "coach")

                if self.cfg.agent_mode == "coach":
                    self.on_state("idle", speak_text or "Coach guidance ready")
                    return

                actions = payload.get("actions") or []
                if not actions:
                    self.on_state("idle", speak_text or "Done")
                    return

                self.on_state("acting", speak_text or "Executing action...")
                for act in actions:
                    if self._abort_event.is_set():
                        self.on_state("idle", "Aborted")
                        return
                    while self._pause_event.is_set():
                        if self._abort_event.is_set():
                            return
                        time.sleep(0.1)

                    risky, reason = is_action_risky(act)
                    atype = str(act.get("type", "wait"))
                    ax = int(act.get("x", 0) * scale_x)
                    ay = int(act.get("y", 0) * scale_y)

                    if risky:
                        self.on_state("waiting_approval", f"Approval needed: {reason}")
                        approved = self.request_approval(atype, f"{reason}\n\nTarget: ({ax}, {ay})")
                        if not approved or self._abort_event.is_set():
                            self._record_log(atype, f"Cancelled risky action: {reason}", "cancelled", risky=True)
                            self.on_state("idle", "Action cancelled by user")
                            return
                        self.on_state("acting", "Approved — executing...")

                    detail = self._execute_single_action(atype, ax, ay, act)
                    history_notes.append(detail)
                    self._record_log(atype, detail, "ok", risky=risky)
                    time.sleep(0.25)

                if payload.get("done"):
                    self.on_state("idle", speak_text or "Task complete")
                    return

            self.on_state("idle", "Max steps reached")
        except Exception as exc:
            self._record_log("error", str(exc), "error")
            self.on_state("error", f"Error: {exc}")
        finally:
            self._running = False

    def _execute_single_action(self, atype: str, x: int, y: int, act: dict[str, Any]) -> str:
        if atype == "click":
            self.controller.click(x, y, button="left", double=False)
            return f"Click ({x}, {y})"
        if atype == "double_click":
            self.controller.click(x, y, button="left", double=True)
            return f"Double-click ({x}, {y})"
        if atype == "right_click":
            self.controller.click(x, y, button="right", double=False)
            return f"Right-click ({x}, {y})"
        if atype == "move":
            self.controller.move_mouse(x, y)
            return f"Move ({x}, {y})"
        if atype == "scroll":
            delta = int(act.get("delta", -360))
            self.controller.scroll(x, y, delta=delta)
            return f"Scroll {delta} at ({x}, {y})"
        if atype == "type":
            txt = str(act.get("text", ""))
            self.controller.type_text(txt)
            preview = txt[:32] + ("..." if len(txt) > 32 else "")
            return f"Typed '{preview}'"
        if atype == "press_key":
            key = str(act.get("key", "enter"))
            self.controller.press_key(key)
            return f"Pressed '{key}'"
        if atype == "wait":
            time.sleep(0.8)
            return "Waited 0.8s"
        return f"Unknown action '{atype}'"
