"""Always-on-top Floating Command Bar, System Tray & Risky Action Approval."""

from __future__ import annotations

import threading
from typing import Any

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from src.agent.planner import ActionLogEntry, HailstoneAgent, SessionMetrics
from src.agent.providers import transcribe_audio
from src.audio.tts import JarvisTTS
from src.audio.wasapi_mic import WasapiMicCapture
from src.config import HailstoneConfig
from src.ui.overlay import CoachOverlay
from src.ui.settings_drawer import SettingsDrawer
from src.ui.setup_dialog import SetupDialog
from src.ui.styles import IceCrystalButton, get_app_icon, get_glass_qss
from src.windows.input_ctrl import SafetyInputMonitor, WindowsInputController


class _NoOpOverlay:
    """Safe fallback if transparent overlay initialization fails on a display."""

    def show_annotations(self, _annotations: list[dict[str, Any]], _duration_ms: int = 9000) -> None:
        pass

    def clear_annotations(self) -> None:
        pass


class CommandBar(QWidget):
    """Sleek dark translucent floating command pill anchored at bottom-center."""

    _sig_state = Signal(str, str)
    _sig_metrics = Signal(object)
    _sig_coach = Signal(list)
    _sig_log = Signal(object)
    _sig_approval = Signal(str, str)
    _sig_mic_level = Signal(float)
    _sig_transcript = Signal(str)
    _sig_summon = Signal()
    _sig_ptt_start = Signal()
    _sig_ptt_stop = Signal()

    def __init__(self, cfg: HailstoneConfig, start_minimized: bool = False) -> None:
        super().__init__()
        self.cfg = cfg
        self._drag_pos: QPoint | None = None
        self._mic_active = False
        self._approval_event = threading.Event()
        self._approval_result = False

        self.setWindowTitle("Hailstone")
        self.setWindowIcon(get_app_icon())
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(get_glass_qss(self.cfg.theme))

        self._build_ui()
        self._position_bottom_center()

        # Core subsystems (safe overlay fallback so display issues never kill src.main)
        try:
            self.overlay: CoachOverlay | _NoOpOverlay = CoachOverlay()
        except Exception:
            self.overlay = _NoOpOverlay()
        self.tts = JarvisTTS()
        self.controller = WindowsInputController()
        self.settings_drawer = SettingsDrawer(self.cfg)
        self.settings_drawer.config_updated.connect(self._on_config_updated)
        self.settings_drawer.pause_inspect_requested.connect(self._on_pause_inspect)
        self.settings_drawer.setup_requested.connect(self._open_setup_dialog)

        self.agent = HailstoneAgent(
            cfg=self.cfg,
            controller=self.controller,
            on_state=lambda s, m: self._sig_state.emit(s, m),
            on_metrics=lambda met: self._sig_metrics.emit(met),
            on_coach_annotations=lambda ann: self._sig_coach.emit(ann),
            on_log=lambda entry: self._sig_log.emit(entry),
            request_approval=self._threadsafe_request_approval,
            on_speak=self.tts.speak,
        )

        self.mic = WasapiMicCapture(
            device_index=self.cfg.mic_device_index,
            noise_suppression=self.cfg.noise_suppression,
            vad_enabled=self.cfg.vad_enabled,
            vad_threshold=self.cfg.vad_threshold,
            on_level=lambda lvl: self._sig_mic_level.emit(lvl),
            on_utterance=self._on_utterance_ready,
        )

        self.safety_monitor = SafetyInputMonitor(
            controller=self.controller,
            on_kill_switch=self._on_kill_switch,
            on_user_interrupt=self._on_user_interrupt,
            on_summon=lambda: self._sig_summon.emit(),
            on_ptt_press=lambda: self._sig_ptt_start.emit(),
            on_ptt_release=lambda: self._sig_ptt_stop.emit(),
        )
        self.safety_monitor.start()

        # Connect thread-safe signals
        self._sig_state.connect(self._apply_state)
        self._sig_metrics.connect(self._apply_metrics)
        self._sig_coach.connect(self.overlay.show_annotations)
        self._sig_log.connect(self.settings_drawer.append_log)
        self._sig_approval.connect(self._show_approval_popup)
        self._sig_mic_level.connect(self.settings_drawer.set_mic_level)
        self._sig_transcript.connect(self._submit_command)
        self._sig_summon.connect(self._toggle_summon)
        self._sig_ptt_start.connect(self._start_mic)
        self._sig_ptt_stop.connect(self._stop_mic_and_send)

        self._setup_tray()
        if not start_minimized:
            self.show()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        pill = QFrame()
        pill.setObjectName("GlassPanel")
        pill.setMinimumWidth(680)
        row = QHBoxLayout(pill)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        self.crystal_btn = IceCrystalButton(38)
        self.crystal_btn.setToolTip("Hailstone Status (Click to toggle Coach/Action)")
        self.crystal_btn.clicked.connect(self._quick_toggle_mode)
        row.addWidget(self.crystal_btn)

        self.prompt_input = QLineEdit()
        self.prompt_input.setPlaceholderText("Ask Hailstone... (e.g. 'Draft an email in Gmail' or 'Show me where to click')")
        self.prompt_input.returnPressed.connect(lambda: self._submit_command(self.prompt_input.text()))
        row.addWidget(self.prompt_input, 1)

        self.mic_btn = QPushButton("Mic")
        self.mic_btn.setToolTip("Toggle WASAPI Voice Input (or hold Ctrl+Space)")
        self.mic_btn.clicked.connect(self._toggle_mic)
        row.addWidget(self.mic_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("DangerBtn")
        self.stop_btn.setToolTip("Abort current task (or press Esc twice)")
        self.stop_btn.clicked.connect(self._on_kill_switch)
        row.addWidget(self.stop_btn)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setFixedWidth(36)
        self.settings_btn.setToolTip("Settings, Mic Tuning, Privacy Blur & Action Log")
        self.settings_btn.clicked.connect(self._toggle_settings)
        row.addWidget(self.settings_btn)

        # Corner live session token / USD cost + status badge
        meta_col = QVBoxLayout()
        meta_col.setSpacing(1)
        self.status_lbl = QLabel("COACH • FAST")
        self.status_lbl.setStyleSheet("color: #7DD3FC; font-size: 10px; font-weight: 700;")
        self.cost_lbl = QLabel("0 tok • $0.0000")
        self.cost_lbl.setStyleSheet("color: #94A3B8; font-size: 10px;")
        meta_col.addWidget(self.status_lbl)
        meta_col.addWidget(self.cost_lbl)
        row.addLayout(meta_col)

        outer.addWidget(pill)
        self._refresh_badge()

    def _position_bottom_center(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        self.adjustSize()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + geo.height() - self.height() - 24
        self.move(x, y)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(get_app_icon(), self)
        menu = QMenu()
        show_act = QAction("Show / Hide Hailstone", self)
        show_act.triggered.connect(self._toggle_summon)
        settings_act = QAction("Settings & Safety", self)
        settings_act.triggered.connect(self._toggle_settings)
        quit_act = QAction("Quit Hailstone", self)
        quit_act.triggered.connect(self._quit_app)
        menu.addAction(show_act)
        menu.addAction(settings_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Hailstone — The Right Thing Studio")
        self.tray.show()

    def _refresh_badge(self) -> None:
        mode = "ACTION" if self.cfg.agent_mode == "action" else "COACH"
        tier = "SMART" if self.cfg.model_tier == "smart" else "FAST"
        demo = " • DEMO" if self.cfg.provider == "demo-mock" else ""
        self.status_lbl.setText(f"{mode} • {tier}{demo}")
        is_white = self.cfg.theme == "glass_white"
        self.status_lbl.setStyleSheet(
            f"color: {'#0284C7' if is_white else '#7DD3FC'}; font-size: 10px; font-weight: 700;"
        )
        self.cost_lbl.setStyleSheet(
            f"color: {'#475569' if is_white else '#94A3B8'}; font-size: 10px;"
        )

    def _quick_toggle_mode(self) -> None:
        self.cfg.agent_mode = "action" if self.cfg.agent_mode == "coach" else "coach"
        self._refresh_badge()

    def _on_config_updated(self) -> None:
        self.setStyleSheet(get_glass_qss(self.cfg.theme))
        self._refresh_badge()
        self.mic.device_index = self.cfg.mic_device_index
        self.mic.noise_suppression = self.cfg.noise_suppression
        self.mic.vad_enabled = self.cfg.vad_enabled

    def _open_setup_dialog(self) -> None:
        dlg = SetupDialog(self.cfg, self)
        if dlg.exec():
            self._on_config_updated()
            self.settings_drawer.setStyleSheet(get_glass_qss(self.cfg.theme))

    def _toggle_settings(self) -> None:
        if self.settings_drawer.isVisible():
            self.settings_drawer.hide()
        else:
            self.settings_drawer.show()
            self.settings_drawer.raise_()

    def _toggle_summon(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()
            self.prompt_input.setFocus()

    def _submit_command(self, text: str) -> None:
        cmd = text.strip()
        if not cmd:
            return
        self.prompt_input.clear()
        self.overlay.clear_annotations()
        self.safety_monitor.set_agent_busy(True)
        self.agent.run_command(cmd)

    def _toggle_mic(self) -> None:
        if self._mic_active:
            self._stop_mic_and_send()
        else:
            self._start_mic()

    def _start_mic(self) -> None:
        if self._mic_active:
            return
        try:
            self.mic.start()
            self._mic_active = True
            self.mic_btn.setText("Listening...")
            self._apply_state("listening", "Listening via WASAPI...")
        except Exception as exc:
            self._apply_state("error", f"Mic error: {exc}")

    def _stop_mic_and_send(self) -> None:
        if not self._mic_active:
            return
        self._mic_active = False
        self.mic_btn.setText("Mic")
        wav_bytes = self.mic.stop(flush_utterance=True)
        self._apply_state("idle", "Ready")
        if wav_bytes:
            threading.Thread(target=self._on_utterance_ready, args=(wav_bytes,), daemon=True).start()

    def _on_utterance_ready(self, wav_bytes: bytes) -> None:
        try:
            self._sig_state.emit("thinking", "Transcribing voice...")
            text, in_tok, out_tok = transcribe_audio(self.cfg, wav_bytes)
            if in_tok or out_tok:
                self.agent.metrics.input_tokens += in_tok
                self.agent.metrics.output_tokens += out_tok
                self._sig_metrics.emit(self.agent.metrics)
            if text:
                self._sig_transcript.emit(text)
            else:
                self._sig_state.emit("idle", "No speech recognized")
        except Exception as exc:
            self._sig_state.emit("error", str(exc))

    def _on_kill_switch(self) -> None:
        self.agent.abort()
        self.tts.stop()
        self.safety_monitor.set_agent_busy(False)
        self._sig_state.emit("idle", "Kill-switch activated (aborted)")

    def _on_user_interrupt(self) -> None:
        if self.agent.is_running:
            self.agent.pause("Paused — manual user input detected")
            self.safety_monitor.set_agent_busy(False)

    def _on_pause_inspect(self) -> None:
        self.agent.pause("Paused for inspection")
        self.safety_monitor.set_agent_busy(False)

    def _apply_state(self, state: str, message: str) -> None:
        self.crystal_btn.set_state(state)
        self.prompt_input.setPlaceholderText(message if message else "Ask Hailstone...")
        if state in ("idle", "error"):
            self.safety_monitor.set_agent_busy(False)

    def _apply_metrics(self, met: SessionMetrics) -> None:
        total = met.input_tokens + met.output_tokens
        self.cost_lbl.setText(f"{total:,} tok • ${met.cost_usd:.4f}")

    def _threadsafe_request_approval(self, action_type: str, detail: str) -> bool:
        self._approval_event.clear()
        self._approval_result = False
        self._sig_approval.emit(action_type, detail)
        self._approval_event.wait()
        return self._approval_result

    def _show_approval_popup(self, action_type: str, detail: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("Hailstone Safety Confirmation")
        box.setWindowIcon(get_app_icon())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(f"Approve risky action: {action_type}?")
        box.setInformativeText(detail)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        res = box.exec()
        self._approval_result = res == QMessageBox.StandardButton.Yes
        self._approval_event.set()

    def _quit_app(self) -> None:
        self.agent.abort()
        self.tts.stop()
        self.safety_monitor.stop()
        self.tray.hide()
        QApplication.quit()

    # Dragging support for frameless floating pill
    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, _event) -> None:  # type: ignore[override]
        self._drag_pos = None
