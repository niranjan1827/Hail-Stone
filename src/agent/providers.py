"""OpenCode-style BYOK multi-provider client (OpenAI, Anthropic, Gemini, Ollama)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import httpx

from src.config import HailstoneConfig, PROVIDERS


@dataclass
class ProviderResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


def test_connection(provider: str, api_key: str, ollama_url: str = "http://localhost:11434") -> tuple[bool, str]:
    """Verify credentials or local Ollama / demo-mock reachability."""
    if provider == "demo-mock":
        return True, "Demo / Playtest mode active (offline, no API key required)"
    key = api_key.strip()
    try:
        with httpx.Client(timeout=10.0) as client:
            if provider == "ollama":
                r = client.get(f"{ollama_url.rstrip('/')}/api/tags")
                if r.status_code == 200:
                    models = [m.get("name", "") for m in r.json().get("models", [])]
                    count = len(models)
                    return True, f"Ollama connected ({count} local model{'s' if count != 1 else ''} ready)"
                return False, f"Ollama returned HTTP {r.status_code}"

            if not key:
                return False, "API key is required for this provider."

            if provider == "openai":
                r = client.get(
                    f"{PROVIDERS['openai']['base_url']}/models",
                    headers={"Authorization": f"Bearer {key}"},
                )
                return (True, "OpenAI key verified") if r.status_code == 200 else (False, f"OpenAI error {r.status_code}: {r.text[:120]}")

            if provider == "anthropic":
                r = client.get(
                    f"{PROVIDERS['anthropic']['base_url']}/models",
                    headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                )
                return (True, "Anthropic key verified") if r.status_code == 200 else (False, f"Anthropic error {r.status_code}: {r.text[:120]}")

            if provider == "gemini":
                r = client.get(f"{PROVIDERS['gemini']['base_url']}/models?key={key}")
                return (True, "Gemini key verified") if r.status_code == 200 else (False, f"Gemini error {r.status_code}: {r.text[:120]}")

        return False, f"Unknown provider: {provider}"
    except Exception as exc:
        return False, f"Connection failed: {exc}"


def _demo_mock_vision_response(user_prompt: str, model: str) -> ProviderResponse:
    """Deterministic offline playtest response for zero-key startup & testing."""
    import json

    low = user_prompt.lower()
    is_risky = any(w in low for w in ("send", "delete", "submit", "email", "remove", "pay"))
    is_coach = "COACH" in user_prompt or "where" in low or "show" in low

    if is_coach and not is_risky:
        payload = {
            "thought": "Demo-mock Coach Mode: highlighting primary target on screen.",
            "speak": "Click the highlighted button in the top-left area.",
            "done": True,
            "coach_annotations": [
                {"type": "circle", "x": 340, "y": 220, "width": 76, "height": 76, "label": "Demo Target"},
                {"type": "arrow", "x": 420, "y": 260, "width": 48, "height": 48, "label": "Click here"},
            ],
            "actions": [],
        }
    elif is_risky:
        payload = {
            "thought": "Demo-mock Action Mode: risky confirmation required before sending/deleting.",
            "speak": "Ready to send. Please confirm this risky action.",
            "done": True,
            "coach_annotations": [],
            "actions": [
                {
                    "type": "press_key",
                    "x": 520,
                    "y": 420,
                    "key": "ctrl+enter",
                    "risky": True,
                    "risky_reason": "Demo-mock safety gate: sending or submitting requires explicit approval.",
                }
            ],
        }
    else:
        payload = {
            "thought": "Demo-mock Action Mode: safe click and type sequence.",
            "speak": "Executing demo action step.",
            "done": True,
            "coach_annotations": [
                {"type": "box", "x": 280, "y": 180, "width": 160, "height": 44, "label": "Active Field"}
            ],
            "actions": [
                {"type": "click", "x": 360, "y": 202, "risky": False},
                {"type": "type", "x": 360, "y": 202, "text": "Hello from Hailstone!", "risky": False},
            ],
        }

    return ProviderResponse(
        text=json.dumps(payload),
        input_tokens=180,
        output_tokens=64,
        model=model,
    )


def call_vision_model(
    cfg: HailstoneConfig,
    system_prompt: str,
    user_prompt: str,
    image_b64: str,
) -> ProviderResponse:
    """Send screenshot + command to the active BYOK provider."""
    provider = cfg.provider
    model = cfg.active_model()
    key = cfg.active_api_key()

    if provider == "demo-mock":
        return _demo_mock_vision_response(user_prompt, model)

    with httpx.Client(timeout=45.0) as client:
        if provider == "openai":
            resp = client.post(
                f"{PROVIDERS['openai']['base_url']}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}", "detail": "high"}},
                            ],
                        },
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            return ProviderResponse(
                text=data["choices"][0]["message"]["content"],
                input_tokens=int(usage.get("prompt_tokens", 0)),
                output_tokens=int(usage.get("completion_tokens", 0)),
                model=model,
            )

        if provider == "anthropic":
            resp = client.post(
                f"{PROVIDERS['anthropic']['base_url']}/messages",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 1200,
                    "temperature": 0.1,
                    "system": system_prompt,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image",
                                    "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64},
                                },
                                {"type": "text", "text": user_prompt},
                            ],
                        }
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            text_blocks = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
            return ProviderResponse(
                text="\n".join(text_blocks),
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                model=model,
            )

        if provider == "gemini":
            resp = client.post(
                f"{PROVIDERS['gemini']['base_url']}/models/{model}:generateContent?key={key}",
                headers={"Content-Type": "application/json"},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": user_prompt},
                                {"inlineData": {"mimeType": "image/jpeg", "data": image_b64}},
                            ],
                        }
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usageMetadata", {})
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return ProviderResponse(
                text=text,
                input_tokens=int(usage.get("promptTokenCount", 0)),
                output_tokens=int(usage.get("candidatesTokenCount", 0)),
                model=model,
            )

        if provider == "ollama":
            base = cfg.ollama_url.rstrip("/")
            resp = client.post(
                f"{base}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt, "images": [image_b64]},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return ProviderResponse(
                text=data.get("message", {}).get("content", "{}"),
                input_tokens=int(data.get("prompt_eval_count", 0)),
                output_tokens=int(data.get("eval_count", 0)),
                model=model,
            )

    raise ValueError(f"Unsupported provider: {provider}")


def transcribe_audio(cfg: HailstoneConfig, wav_bytes: bytes) -> tuple[str, int, int]:
    """Transcribe WAV audio using OpenAI Whisper or Gemini native audio."""
    provider = cfg.provider
    key = cfg.active_api_key()

    if provider == "demo-mock":
        return "Show me where to click on screen", 42, 12

    with httpx.Client(timeout=30.0) as client:
        if provider == "openai" and key:
            resp = client.post(
                f"{PROVIDERS['openai']['base_url']}/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={"model": "whisper-1"},
                files={"file": ("speech.wav", wav_bytes, "audio/wav")},
            )
            resp.raise_for_status()
            return resp.json().get("text", "").strip(), 0, 0

        if provider == "gemini" and key:
            b64_wav = base64.b64encode(wav_bytes).decode("ascii")
            resp = client.post(
                f"{PROVIDERS['gemini']['base_url']}/models/gemini-2.5-flash:generateContent?key={key}",
                headers={"Content-Type": "application/json"},
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": "Transcribe the user's spoken command accurately. Return only the transcript text."},
                                {"inlineData": {"mimeType": "audio/wav", "data": b64_wav}},
                            ],
                        }
                    ]
                },
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usageMetadata", {})
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return text, int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0))

    raise RuntimeError(
        "Voice transcription requires an OpenAI or Gemini API key (or type your command in the bar)."
    )
