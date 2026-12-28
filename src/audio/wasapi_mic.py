"""Windows-first WASAPI low-latency microphone capture, noise suppression & VAD."""

from __future__ import annotations

import io
import threading
import time
import wave
from dataclasses import dataclass
from typing import Callable

import numpy as np
import sounddevice as sd


@dataclass
class MicDevice:
    index: int
    name: str
    host_api: str
    sample_rate: int
    is_wasapi: bool


def list_input_devices() -> list[MicDevice]:
    """Return available input devices, prioritizing Windows WASAPI devices."""
    devices = sd.query_devices()
    host_apis = sd.query_hostapis()
    results: list[MicDevice] = []
    for idx, dev in enumerate(devices):
        if int(dev.get("max_input_channels", 0)) <= 0:
            continue
        api_idx = int(dev.get("hostapi", 0))
        api_name = str(host_apis[api_idx]["name"]) if api_idx < len(host_apis) else "Unknown"
        is_wasapi = "wasapi" in api_name.lower()
        results.append(
            MicDevice(
                index=idx,
                name=str(dev["name"]),
                host_api=api_name,
                sample_rate=int(dev.get("default_samplerate", 16000)),
                is_wasapi=is_wasapi,
            )
        )
    # Put WASAPI devices first for best Windows quality/latency
    results.sort(key=lambda d: (not d.is_wasapi, d.index))
    return results


def _suppress_noise(chunk: np.ndarray, prev_sample: float, prev_out: float) -> tuple[np.ndarray, float, float]:
    """Lightweight DC-offset removal + 80Hz high-pass + soft noise gate."""
    if chunk.size == 0:
        return chunk, prev_sample, prev_out

    # Simple 1st-order high-pass filter (alpha ~ 0.97 at 16kHz removes rumble/hum)
    alpha = 0.97
    filtered = np.empty_like(chunk, dtype=np.float32)
    x_prev = prev_sample
    y_prev = prev_out
    for i, x in enumerate(chunk):
        y = alpha * (y_prev + float(x) - x_prev)
        filtered[i] = y
        x_prev = float(x)
        y_prev = y

    # Soft noise gate below -48 dB
    rms = float(np.sqrt(np.mean(filtered * filtered)))
    if rms < 0.004:
        filtered *= 0.15
    return filtered, x_prev, y_prev


def encode_wav_bytes(audio_f32: np.ndarray, sample_rate: int = 16000) -> bytes:
    """Encode float32 [-1, 1] mono audio to 16-bit PCM WAV bytes."""
    clipped = np.clip(audio_f32, -1.0, 1.0)
    pcm16 = (clipped * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


class WasapiMicCapture:
    """Low-latency WASAPI microphone stream with VAD and live level metering."""

    def __init__(
        self,
        device_index: int | None = None,
        sample_rate: int = 16000,
        noise_suppression: bool = True,
        vad_enabled: bool = True,
        vad_threshold: float = 0.025,
        on_level: Callable[[float], None] | None = None,
        on_utterance: Callable[[bytes], None] | None = None,
    ) -> None:
        self.device_index = device_index
        self.sample_rate = sample_rate
        self.noise_suppression = noise_suppression
        self.vad_enabled = vad_enabled
        self.vad_threshold = vad_threshold
        self.on_level = on_level
        self.on_utterance = on_utterance

        self._stream: sd.InputStream | None = None
        self._running = False
        self._lock = threading.Lock()
        self._frames: list[np.ndarray] = []
        self._speech_active = False
        self._last_speech_ts = 0.0
        self._hp_x = 0.0
        self._hp_y = 0.0

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._frames.clear()
        self._speech_active = False
        self._stream = sd.InputStream(
            device=self.device_index,
            channels=1,
            samplerate=self.sample_rate,
            dtype="float32",
            blocksize=1024,
            latency="low",
            callback=self._audio_callback,
        )
        self._stream.start()

    def stop(self, flush_utterance: bool = False) -> bytes | None:
        if not self._running:
            return None
        self._running = False
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

        with self._lock:
            if flush_utterance and self._frames:
                audio = np.concatenate(self._frames)
                self._frames.clear()
                return encode_wav_bytes(audio, self.sample_rate)
            self._frames.clear()
        return None

    def _audio_callback(self, indata: np.ndarray, _frames: int, _time_info: object, _status: object) -> None:
        if not self._running:
            return
        mono = indata[:, 0].copy()
        if self.noise_suppression:
            mono, self._hp_x, self._hp_y = _suppress_noise(mono, self._hp_x, self._hp_y)

        rms = float(np.sqrt(np.mean(mono * mono)))
        level = min(1.0, rms * 6.5)
        if self.on_level:
            self.on_level(level)

        now = time.monotonic()
        with self._lock:
            if not self.vad_enabled:
                self._frames.append(mono)
                return

            if rms >= self.vad_threshold:
                self._speech_active = True
                self._last_speech_ts = now
                self._frames.append(mono)
            elif self._speech_active:
                self._frames.append(mono)
                # 0.9s silence hangover -> emit utterance
                if now - self._last_speech_ts >= 0.9:
                    audio = np.concatenate(self._frames)
                    self._frames.clear()
                    self._speech_active = False
                    if audio.size >= int(self.sample_rate * 0.35) and self.on_utterance:
                        wav_bytes = encode_wav_bytes(audio, self.sample_rate)
                        threading.Thread(target=self.on_utterance, args=(wav_bytes,), daemon=True).start()


def test_microphone(device_index: int | None = None, duration_sec: float = 2.0, noise_suppression: bool = True) -> dict[str, float | bool]:
    """Record a short 2s sample to verify Windows mic input & return peak/RMS."""
    sr = 16000
    rec = sd.rec(int(sr * duration_sec), samplerate=sr, channels=1, dtype="float32", device=device_index)
    sd.wait()
    mono = rec[:, 0]
    if noise_suppression:
        mono, _, _ = _suppress_noise(mono, 0.0, 0.0)
    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
    return {"ok": peak > 0.002, "peak": round(peak, 4), "rms": round(rms, 4)}
