"""Unit tests for Hailstone core modules."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from src.agent.planner import extract_json_payload, is_action_risky
from src.audio.wasapi_mic import _suppress_noise, encode_wav_bytes
from src.config import HailstoneConfig, estimate_cost_usd, load_config, save_config
from src.windows.screen import apply_privacy_masks


def test_config_roundtrip_and_pricing(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    cfg = HailstoneConfig(provider="gemini", model_tier="smart", tts_enabled=True)
    cfg.api_keys["gemini"] = "AIza-test-key"
    save_config(cfg, cfg_file)

    loaded = load_config(cfg_file)
    assert loaded.provider == "gemini"
    assert loaded.active_api_key() == "AIza-test-key"
    assert loaded.active_model() == "gemini-2.5-pro"
    assert loaded.tts_enabled is True
    assert estimate_cost_usd("gpt-4o-mini", 1_000_000, 0) == 0.15
    assert estimate_cost_usd("qwen2.5vl:3b", 50_000, 5_000) == 0.0


def test_extract_json_and_risky_detection() -> None:
    fenced = '```json\n{"thought":"ok","speak":"Done","done":true,"actions":[]}\n```'
    parsed = extract_json_payload(fenced)
    assert parsed["done"] is True

    risky, reason = is_action_risky({"type": "press_key", "key": "ctrl+enter"})
    assert risky is True
    assert "ctrl+enter" in reason

    risky2, _ = is_action_risky({"type": "type", "text": "rm -rf /tmp/test"})
    assert risky2 is True

    safe, _ = is_action_risky({"type": "click", "x": 100, "y": 200})
    assert safe is False


def test_privacy_blackout_mask() -> None:
    img = Image.new("RGB", (200, 200), (255, 255, 255))
    masked = apply_privacy_masks(
        img,
        regions=[{"name": "secret", "x": 20, "y": 20, "width": 60, "height": 60, "mode": "blackout", "enabled": True}],
        window_keywords=[],
    )
    assert masked.getpixel((40, 40)) == (6, 10, 20)
    assert masked.getpixel((150, 150)) == (255, 255, 255)


def test_audio_noise_suppression_and_wav() -> None:
    samples = np.sin(np.linspace(0, 20, 1600)).astype(np.float32) * 0.2
    filtered, _, _ = _suppress_noise(samples, 0.0, 0.0)
    assert filtered.shape == samples.shape
    wav = encode_wav_bytes(filtered, 16000)
    assert wav[:4] == b"RIFF"


def test_offline_playtest_e2e() -> None:
    from scripts.playtest_offline import run_offline_playtest

    res = run_offline_playtest()
    assert res["coach_annotations"] >= 1
    assert res["actions_executed"] >= 3
    assert res["approvals_prompted"] == 2
    assert res["log_entries"] >= 4
