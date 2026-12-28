"""Local-only configuration, provider presets, and token pricing for Hailstone."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


PROVIDERS: dict[str, dict[str, Any]] = {
    "openai": {
        "label": "OpenAI",
        "requires_key": True,
        "fast_model": "gpt-4o-mini",
        "smart_model": "gpt-4o",
        "base_url": "https://api.openai.com/v1",
    },
    "anthropic": {
        "label": "Anthropic",
        "requires_key": True,
        "fast_model": "claude-3-5-haiku-latest",
        "smart_model": "claude-sonnet-4-20250514",
        "base_url": "https://api.anthropic.com/v1",
    },
    "gemini": {
        "label": "Gemini",
        "requires_key": True,
        "fast_model": "gemini-2.5-flash",
        "smart_model": "gemini-2.5-pro",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    },
    "ollama": {
        "label": "Local Ollama (Free / Offline)",
        "requires_key": False,
        "fast_model": "qwen2.5vl:3b",
        "smart_model": "qwen2.5vl:7b",
        "base_url": "http://localhost:11434",
    },
    "demo-mock": {
        "label": "Demo / Playtest (No API Key)",
        "requires_key": False,
        "fast_model": "hailstone-demo-fast",
        "smart_model": "hailstone-demo-smart",
        "base_url": "local://demo-mock",
    },
}

# Approximate USD per 1M tokens (input, output) for live session cost estimation.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "qwen2.5vl:3b": (0.0, 0.0),
    "qwen2.5vl:7b": (0.0, 0.0),
    "hailstone-demo-fast": (0.0, 0.0),
    "hailstone-demo-smart": (0.0, 0.0),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD cost for a single model call."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.50, 1.50))
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0


@dataclass
class PrivacyRegion:
    """Normalized or pixel-based screen region to blur/blackout before AI upload."""

    name: str
    x: int
    y: int
    width: int
    height: int
    mode: str = "blur"  # "blur" | "blackout"
    enabled: bool = True


@dataclass
class HailstoneConfig:
    """User preferences & BYOK credentials stored strictly locally."""

    provider: str = "demo-mock"
    api_keys: dict[str, str] = field(default_factory=dict)
    ollama_url: str = "http://localhost:11434"
    ollama_fast_model: str = "qwen2.5vl:3b"
    ollama_smart_model: str = "qwen2.5vl:7b"

    theme: str = "glass_obsidian"  # "glass_obsidian" | "glass_white"
    model_tier: str = "fast"  # "fast" | "smart"
    agent_mode: str = "coach"  # "coach" | "action"
    tts_enabled: bool = False

    # Windows Mic Tuning (WASAPI)
    mic_device_index: int | None = None
    noise_suppression: bool = True
    vad_enabled: bool = True
    vad_threshold: float = 0.025
    ptt_hotkey: str = "ctrl+space"

    # Global Hotkeys & Windows Integration
    summon_hotkey: str = "alt+space"
    kill_switch_key: str = "esc+esc"
    launch_on_startup: bool = False
    first_run_complete: bool = False

    # Screen Privacy Blur
    privacy_blur_enabled: bool = False
    privacy_regions: list[dict[str, Any]] = field(default_factory=list)
    privacy_window_keywords: list[str] = field(
        default_factory=lambda: ["1Password", "Bitwarden", "KeePass", "Bank"]
    )

    def active_api_key(self) -> str:
        return self.api_keys.get(self.provider, "").strip()

    def active_model(self) -> str:
        if self.provider == "ollama":
            return self.ollama_smart_model if self.model_tier == "smart" else self.ollama_fast_model
        preset = PROVIDERS.get(self.provider, PROVIDERS["openai"])
        return preset["smart_model"] if self.model_tier == "smart" else preset["fast_model"]


def get_config_path() -> Path:
    """Return the local user config path in %APPDATA%\\Hailstone\\config.json with workspace fallback."""
    appdata = os.environ.get("APPDATA")
    candidates = [
        Path(appdata) / "Hailstone" if appdata else Path.home() / ".hailstone",
        Path(__file__).resolve().parent.parent / ".hailstone",
    ]
    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            cfg_file = base / "config.json"
            # Probe read/stat permission
            cfg_file.exists()
            return cfg_file
        except OSError:
            continue
    return Path(__file__).resolve().parent.parent / ".hailstone" / "config.json"


def load_config(path: Path | None = None) -> HailstoneConfig:
    """Load local Hailstone config, falling back to defaults if missing or inaccessible."""
    try:
        cfg_path = path or get_config_path()
        if not cfg_path.exists():
            return HailstoneConfig()
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        defaults = asdict(HailstoneConfig())
        merged = {**defaults, **{k: v for k, v in raw.items() if k in defaults}}
        return HailstoneConfig(**merged)
    except Exception:
        return HailstoneConfig()


def save_config(cfg: HailstoneConfig, path: Path | None = None) -> Path:
    """Persist config strictly locally to user AppData (never committed)."""
    cfg_path = path or get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    return cfg_path
