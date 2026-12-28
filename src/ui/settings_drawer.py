"""Collapsible Settings & Safety Drawer for Hailstone."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.agent.planner import ActionLogEntry
from src.agent.providers import test_connection
from src.audio.wasapi_mic import list_input_devices, test_microphone
from src.config import HailstoneConfig, PROVIDERS, save_config
from src.ui.styles import get_app_icon, get_glass_qss
from src.windows.startup import set_launch_on_startup


class SettingsDrawer(QDialog):
    """Collapsible Settings, Mic Tuning, Privacy Blur & Action Log drawer."""

    config_updated = Signal()
    pause_inspect_requested = Signal()
    setup_requested = Signal()

    def __init__(self, cfg: HailstoneConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Hailstone Settings & Safety")
        self.setWindowIcon(get_app_icon())
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(470, 680)
        self.setStyleSheet(get_glass_qss(self.cfg.theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setSpacing(12)

        # 1. Provider & Fast/Smart Model Switcher
        layout.addWidget(self._section_label("AI Provider & Model Tier"))
        self.provider_combo = QComboBox()
        for pid, meta in PROVIDERS.items():
            self.provider_combo.addItem(meta["label"], pid)
        self.provider_combo.setCurrentIndex(max(0, self.provider_combo.findData(self.cfg.provider)))
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        layout.addWidget(self.provider_combo)

        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addWidget(self.key_input)

        key_row = QHBoxLayout()
        test_conn_btn = QPushButton("Test Connection")
        test_conn_btn.clicked.connect(self._test_conn)
        byok_btn = QPushButton("BYOK Setup")
        byok_btn.clicked.connect(self.setup_requested.emit)
        self.conn_status = QLabel("")
        key_row.addWidget(test_conn_btn)
        key_row.addWidget(byok_btn)
        key_row.addWidget(self.conn_status, 1)
        layout.addLayout(key_row)

        # Dual Glassmorphic Theme Switcher
        layout.addWidget(self._section_label("Glassmorphic Theme"))
        theme_row = QHBoxLayout()
        self.obsidian_btn = QPushButton("Glass-Obsidian (Dark)")
        self.white_btn = QPushButton("Glass-White (Light)")
        self.obsidian_btn.clicked.connect(lambda: self._set_theme("glass_obsidian"))
        self.white_btn.clicked.connect(lambda: self._set_theme("glass_white"))
        theme_row.addWidget(self.obsidian_btn)
        theme_row.addWidget(self.white_btn)
        layout.addLayout(theme_row)

        tier_row = QHBoxLayout()
        self.fast_btn = QPushButton("Fast Model (Low Cost)")
        self.smart_btn = QPushButton("Smart Model (Complex)")
        self.fast_btn.clicked.connect(lambda: self._set_tier("fast"))
        self.smart_btn.clicked.connect(lambda: self._set_tier("smart"))
        tier_row.addWidget(self.fast_btn)
        tier_row.addWidget(self.smart_btn)
        layout.addLayout(tier_row)

        # 2. Mode Toggle (Coach vs Action) & Two-Way Voice
        layout.addWidget(self._section_label("Agent Mode & Voice"))
        mode_row = QHBoxLayout()
        self.coach_btn = QPushButton("Coach Mode (Overlay Only)")
        self.action_btn = QPushButton("Action Mode (Full Control)")
        self.coach_btn.clicked.connect(lambda: self._set_mode("coach"))
        self.action_btn.clicked.connect(lambda: self._set_mode("action"))
        mode_row.addWidget(self.coach_btn)
        mode_row.addWidget(self.action_btn)
        layout.addLayout(mode_row)

        self.tts_chk = QCheckBox("Two-Way Jarvis Voice (Speak concise replies aloud)")
        self.tts_chk.setChecked(self.cfg.tts_enabled)
        layout.addWidget(self.tts_chk)

        # 3. Windows Mic Tuning (WASAPI)
        layout.addWidget(self._section_label("Windows Mic Tuning (WASAPI)"))
        self.mic_combo = QComboBox()
        self._populate_mics()
        layout.addWidget(self.mic_combo)

        self.ns_chk = QCheckBox("Built-in Noise Suppression (80Hz HPF + Noise Gate)")
        self.ns_chk.setChecked(self.cfg.noise_suppression)
        self.vad_chk = QCheckBox("Voice Activity Detection (Auto-send on pause)")
        self.vad_chk.setChecked(self.cfg.vad_enabled)
        layout.addWidget(self.ns_chk)
        layout.addWidget(self.vad_chk)

        mic_row = QHBoxLayout()
        self.mic_level = QProgressBar()
        self.mic_level.setRange(0, 100)
        self.mic_level.setValue(0)
        self.test_mic_btn = QPushButton("Test Mic")
        self.test_mic_btn.clicked.connect(self._on_test_mic)
        mic_row.addWidget(self.mic_level, 1)
        mic_row.addWidget(self.test_mic_btn)
        layout.addLayout(mic_row)
        self.mic_status = QLabel(f"Push-to-Talk Hotkey: {self.cfg.ptt_hotkey.upper()}")
        self.mic_status.setStyleSheet("color: #94A3B8; font-size: 11px;")
        layout.addWidget(self.mic_status)

        # 4. Screen Privacy Blur
        layout.addWidget(self._section_label("Screen Privacy Blur"))
        self.privacy_chk = QCheckBox("Auto-blur sensitive windows & regions before AI upload")
        self.privacy_chk.setChecked(self.cfg.privacy_blur_enabled)
        layout.addWidget(self.privacy_chk)
        self.privacy_kw_input = QLineEdit(", ".join(self.cfg.privacy_window_keywords))
        self.privacy_kw_input.setPlaceholderText("Window keywords: 1Password, Bitwarden, Bank...")
        layout.addWidget(self.privacy_kw_input)

        # 5. Windows Integration & Hotkeys
        layout.addWidget(self._section_label("Windows Integration & Hotkeys"))
        self.startup_chk = QCheckBox("Launch on Windows startup (minimized to tray)")
        self.startup_chk.setChecked(self.cfg.launch_on_startup)
        layout.addWidget(self.startup_chk)

        hk_row = QHBoxLayout()
        self.summon_input = QLineEdit(self.cfg.summon_hotkey)
        self.ptt_input = QLineEdit(self.cfg.ptt_hotkey)
        hk_row.addWidget(QLabel("Summon:"))
        hk_row.addWidget(self.summon_input)
        hk_row.addWidget(QLabel("PTT:"))
        hk_row.addWidget(self.ptt_input)
        layout.addLayout(hk_row)
        kill_lbl = QLabel("Instant Global Kill-Switch: Press Esc twice (Esc+Esc)")
        kill_lbl.setStyleSheet("color: #7DD3FC; font-size: 11px;")
        layout.addWidget(kill_lbl)

        # 6. Collapsible Action History & Pause/Inspect Log
        log_hdr = QHBoxLayout()
        self.log_toggle_btn = QPushButton("Action History Log ▾")
        self.log_toggle_btn.clicked.connect(self._toggle_log)
        pause_btn = QPushButton("Pause & Inspect")
        pause_btn.clicked.connect(self.pause_inspect_requested.emit)
        log_hdr.addWidget(self.log_toggle_btn)
        log_hdr.addWidget(pause_btn)
        layout.addLayout(log_hdr)

        self.log_list = QListWidget()
        self.log_list.setMaximumHeight(150)
        layout.addWidget(self.log_list)

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        save_btn = QPushButton("Save & Apply Settings")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save)
        outer.addWidget(save_btn)

        self._on_provider_changed()
        self._refresh_toggle_styles()

    @staticmethod
    def _section_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #7DD3FC; font-weight: 700; font-size: 12px; margin-top: 6px;")
        return lbl

    def _populate_mics(self) -> None:
        self.mic_combo.clear()
        self.mic_combo.addItem("System Default (Auto WASAPI)", None)
        try:
            for dev in list_input_devices():
                tag = "WASAPI" if dev.is_wasapi else dev.host_api
                self.mic_combo.addItem(f"[{tag}] {dev.name}", dev.index)
        except Exception:
            pass
        idx = self.mic_combo.findData(self.cfg.mic_device_index)
        if idx >= 0:
            self.mic_combo.setCurrentIndex(idx)

    def _on_provider_changed(self) -> None:
        pid = self.provider_combo.currentData()
        if PROVIDERS[pid]["requires_key"]:
            self.key_input.setEnabled(True)
            self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.key_input.setText(self.cfg.api_keys.get(pid, ""))
            self.key_input.setPlaceholderText("Paste API key")
        elif pid == "demo-mock":
            self.key_input.setEnabled(False)
            self.key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.key_input.setText("local://demo-mock")
        else:
            self.key_input.setEnabled(True)
            self.key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.key_input.setText(self.cfg.ollama_url)
            self.key_input.setPlaceholderText("http://localhost:11434")

    def _test_conn(self) -> None:
        pid = self.provider_combo.currentData()
        val = self.key_input.text().strip()
        ok, msg = test_connection(pid, val if PROVIDERS[pid]["requires_key"] else "", val or self.cfg.ollama_url)
        self.conn_status.setText(msg)
        self.conn_status.setStyleSheet("color: #34D399;" if ok else "color: #F87171;")

    def _set_tier(self, tier: str) -> None:
        self.cfg.model_tier = tier
        self._refresh_toggle_styles()

    def _set_mode(self, mode: str) -> None:
        self.cfg.agent_mode = mode
        self._refresh_toggle_styles()

    def _set_theme(self, theme: str) -> None:
        self.cfg.theme = theme
        self.setStyleSheet(get_glass_qss(theme))
        self._refresh_toggle_styles()

    def _refresh_toggle_styles(self) -> None:
        active = "background-color: rgba(56, 189, 248, 0.34); border: 1.5px solid #38BDF8;"
        self.fast_btn.setStyleSheet(active if self.cfg.model_tier == "fast" else "")
        self.smart_btn.setStyleSheet(active if self.cfg.model_tier == "smart" else "")
        self.coach_btn.setStyleSheet(active if self.cfg.agent_mode == "coach" else "")
        self.action_btn.setStyleSheet(active if self.cfg.agent_mode == "action" else "")
        self.obsidian_btn.setStyleSheet(active if self.cfg.theme == "glass_obsidian" else "")
        self.white_btn.setStyleSheet(active if self.cfg.theme == "glass_white" else "")

    def _on_test_mic(self) -> None:
        self.mic_status.setText("Listening for 2 seconds...")
        try:
            res = test_microphone(self.mic_combo.currentData(), 2.0, self.ns_chk.isChecked())
            self.mic_level.setValue(min(100, int(float(res["peak"]) * 100)))
            self.mic_status.setText(
                f"Mic OK (peak {res['peak']}, rms {res['rms']})" if res["ok"] else "No audio detected — check mic"
            )
        except Exception as exc:
            self.mic_status.setText(f"Mic test failed: {exc}")

    def _toggle_log(self) -> None:
        vis = not self.log_list.isVisible()
        self.log_list.setVisible(vis)
        self.log_toggle_btn.setText("Action History Log ▾" if vis else "Action History Log ▸")

    def append_log(self, entry: ActionLogEntry) -> None:
        prefix = "⚠️ " if entry.risky else ""
        self.log_list.insertItem(0, f"[{entry.timestamp}] {prefix}{entry.action_type}: {entry.detail} ({entry.status})")

    def set_mic_level(self, level: float) -> None:
        self.mic_level.setValue(max(0, min(100, int(level * 100))))

    def _save(self) -> None:
        pid = self.provider_combo.currentData()
        self.cfg.provider = pid
        if PROVIDERS[pid]["requires_key"]:
            self.cfg.api_keys[pid] = self.key_input.text().strip()
        else:
            self.cfg.ollama_url = self.key_input.text().strip() or "http://localhost:11434"

        self.cfg.tts_enabled = self.tts_chk.isChecked()
        self.cfg.mic_device_index = self.mic_combo.currentData()
        self.cfg.noise_suppression = self.ns_chk.isChecked()
        self.cfg.vad_enabled = self.vad_chk.isChecked()
        self.cfg.privacy_blur_enabled = self.privacy_chk.isChecked()
        self.cfg.privacy_window_keywords = [
            k.strip() for k in self.privacy_kw_input.text().split(",") if k.strip()
        ]
        self.cfg.launch_on_startup = self.startup_chk.isChecked()
        self.cfg.summon_hotkey = self.summon_input.text().strip() or "alt+space"
        self.cfg.ptt_hotkey = self.ptt_input.text().strip() or "ctrl+space"

        set_launch_on_startup(self.cfg.launch_on_startup)
        save_config(self.cfg)
        self.config_updated.emit()
        self.hide()
