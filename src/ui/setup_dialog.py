"""First-Run / OpenCode-style BYOK API Setup Screen for Hailstone."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from src.agent.providers import test_connection
from src.config import HailstoneConfig, PROVIDERS, save_config
from src.ui.styles import get_app_icon, get_glass_qss


class SetupDialog(QDialog):
    """Clean OpenCode-style BYOK setup dialog."""

    def __init__(self, cfg: HailstoneConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Hailstone Setup — The Right Thing Studio")
        self.setWindowIcon(get_app_icon())
        self.setFixedSize(460, 360)
        self.setStyleSheet(get_glass_qss(self.cfg.theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)

        header = QHBoxLayout()
        from src.ui.styles import IceCrystalButton

        crystal = IceCrystalButton(44)
        header.addWidget(crystal)
        title_box = QVBoxLayout()
        title = QLabel("Welcome to Hailstone")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #F8FAFC;")
        sub = QLabel("Open-source Windows AI agent • Bring Your Own Key")
        sub.setStyleSheet("font-size: 12px; color: #7DD3FC;")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addLayout(title_box)
        header.addStretch()
        root.addLayout(header)

        root.addWidget(QLabel("AI Provider"))
        self.provider_combo = QComboBox()
        for pid, meta in PROVIDERS.items():
            self.provider_combo.addItem(meta["label"], pid)
        idx = self.provider_combo.findData(self.cfg.provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        root.addWidget(self.provider_combo)

        self.key_label = QLabel("API Key (stored strictly locally on this PC)")
        root.addWidget(self.key_label)
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Paste your API key (sk-..., AIza..., etc.)")
        root.addWidget(self.key_input)

        btn_row = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.clicked.connect(self._on_test)
        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        btn_row.addWidget(self.test_btn)
        btn_row.addWidget(self.status_lbl, 1)
        root.addLayout(btn_row)

        root.addStretch()

        self.launch_btn = QPushButton("Launch Hailstone")
        self.launch_btn.setObjectName("PrimaryBtn")
        self.launch_btn.setMinimumHeight(40)
        self.launch_btn.clicked.connect(self._on_launch)
        root.addWidget(self.launch_btn)

        self._on_provider_changed()

    def _on_provider_changed(self) -> None:
        pid = self.provider_combo.currentData()
        meta = PROVIDERS[pid]
        if meta["requires_key"]:
            self.key_label.setText("API Key (stored strictly locally in AppData)")
            self.key_input.setEnabled(True)
            self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.key_input.setPlaceholderText("Paste your API key here")
            self.key_input.setText(self.cfg.api_keys.get(pid, ""))
        elif pid == "demo-mock":
            self.key_label.setText("Offline Demo / Playtest Mode (No API key required)")
            self.key_input.setEnabled(False)
            self.key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.key_input.setText("local://demo-mock")
        else:
            self.key_label.setText("Local Ollama Endpoint (No API key required)")
            self.key_input.setEnabled(True)
            self.key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.key_input.setText(self.cfg.ollama_url)
        self.status_lbl.setText("")

    def _apply_inputs(self) -> None:
        pid = self.provider_combo.currentData()
        self.cfg.provider = pid
        if PROVIDERS[pid]["requires_key"]:
            self.cfg.api_keys[pid] = self.key_input.text().strip()
        else:
            self.cfg.ollama_url = self.key_input.text().strip() or "http://localhost:11434"

    def _on_test(self) -> None:
        self._apply_inputs()
        self.status_lbl.setText("Testing...")
        self.status_lbl.setStyleSheet("color: #7DD3FC;")
        ok, msg = test_connection(self.cfg.provider, self.cfg.active_api_key(), self.cfg.ollama_url)
        self.status_lbl.setText(msg)
        self.status_lbl.setStyleSheet("color: #34D399;" if ok else "color: #F87171;")

    def _on_launch(self) -> None:
        self._apply_inputs()
        self.cfg.first_run_complete = True
        save_config(self.cfg)
        self.accept()
