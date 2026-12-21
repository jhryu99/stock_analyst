from __future__ import annotations

import json
import os
import time
from typing import Any

import requests


class GeminiError(RuntimeError):
    pass


def generate_json(system_instruction: str, prompt: str, temperature: float = 0.2, model_override: str | None = None) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = (model_override or os.getenv("GEMINI_MODEL", "").strip() or "gemini-4-hydrogen").strip()
    if not api_key:
        raise GeminiError("GEMINI_API_KEY is not configured")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "maxOutputTokens": 8192,
        },
    }
    last_error = None
    for attempt in range(3):
        try:
            response = requests.post(url, headers={"x-goog-api-key": api_key},
                                     json=payload, timeout=120)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            if not response.ok:
                raise GeminiError(f"Gemini HTTP {response.status_code}: {response.text[:1200]}")
            data = response.json()
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            text = "\n".join(p.get("text", "") for p in parts if p.get("text"))
            if not text:
                raise GeminiError(f"Gemini returned no text: {json.dumps(data)[:1000]}")
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                # Conservative extraction for occasional JSON fences or leading commentary.
                start, end = text.find("{"), text.rfind("}")
                if start >= 0 and end > start:
                    return json.loads(text[start:end + 1])
                raise GeminiError(f"Gemini response was not valid JSON: {text[:800]}")
        except (requests.RequestException, GeminiError) as exc:
            last_error = exc
            if attempt < 2 and not isinstance(exc, GeminiError):
                time.sleep(2 ** attempt)
                continue
            if isinstance(exc, GeminiError):
                raise
    raise GeminiError(str(last_error or "Unknown Gemini API error"))
