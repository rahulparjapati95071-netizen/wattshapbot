"""Configurable multi-provider AI model router (Gemini primary, NVIDIA NIM, Study Coach fallback)."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import time
from typing import Any

import requests

from config import AppConfig

logger = logging.getLogger("study_coach_bot.ai_router")

DEFAULT_TIMEOUT_SECONDS = 40


@dataclass(frozen=True)
class ModelGenerationResult:
    """Normalized AI generation output with provider/model/token telemetry."""

    text: str
    provider: str
    model_version: str
    token_usage: dict[str, int] = field(default_factory=dict)
    latency_ms: int = 0
    sources: list[str] = field(default_factory=list)


class ModelRouter:
    """Routes text, JSON, search-grounded, and multimodal requests across configured providers."""

    def __init__(self, cfg: AppConfig | None = None) -> None:
        self.cfg = cfg or AppConfig.from_env()

    def _gemini_keys(self) -> list[str]:
        keys: list[str] = []
        for k in (self.cfg.gemini_api_key, self.cfg.google_backup_key):
            if k and k not in keys:
                keys.append(k)
        return keys

    def _gemini_models(self, *, is_vision: bool = False) -> tuple[str, ...]:
        primary = self.cfg.gemini_vision_model if is_vision else self.cfg.gemini_text_model
        models = [m for m in (primary, self.cfg.gemini_lite_model) if m]
        return tuple(dict.fromkeys(models))

    def generate(
        self,
        prompt: str,
        *,
        parts: list[dict[str, Any]] | None = None,
        use_search: bool = False,
        json_mode: bool = False,
        is_vision: bool = False,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> ModelGenerationResult:
        req_parts = parts if parts is not None else [{"text": prompt}]
        started = time.monotonic()

        for api_key in self._gemini_keys():
            for model_name in self._gemini_models(is_vision=is_vision):
                payload: dict[str, Any] = {"contents": [{"parts": req_parts}]}
                if use_search:
                    payload["tools"] = [{"google_search": {}}]
                if json_mode:
                    payload["generationConfig"] = {
                        "responseMimeType": "application/json",
                        "temperature": 0.2,
                        "maxOutputTokens": 8192,
                    }
                endpoint = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model_name}:generateContent?key={api_key}"
                )
                try:
                    resp = requests.post(endpoint, json=payload, timeout=timeout_seconds)
                    resp.raise_for_status()
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        continue
                    cand = candidates[0]
                    resp_parts = (cand.get("content") or {}).get("parts") or []
                    text = "\n".join(str(p.get("text", "")) for p in resp_parts if p.get("text")).strip()
                    if not text:
                        continue

                    sources: list[str] = []
                    if use_search:
                        chunks = ((cand.get("groundingMetadata") or {}).get("groundingChunks")) or []
                        seen: set[str] = set()
                        for chunk in chunks:
                            web = chunk.get("web") or {}
                            uri = str(web.get("uri", "")).strip()
                            title = str(web.get("title", "")).strip() or uri
                            if uri and uri not in seen:
                                seen.add(uri)
                                sources.append(f"• {title}: {uri}")
                            if len(sources) >= 3:
                                break
                        if sources:
                            text = f"{text}\n\n*Sources:*\n" + "\n".join(sources)

                    usage_meta = data.get("usageMetadata") or {}
                    usage = {
                        "prompt_tokens": int(usage_meta.get("promptTokenCount") or 0),
                        "output_tokens": int(usage_meta.get("candidatesTokenCount") or 0),
                        "total_tokens": int(usage_meta.get("totalTokenCount") or 0),
                    }
                    return ModelGenerationResult(
                        text=text,
                        provider="gemini",
                        model_version=model_name,
                        token_usage=usage,
                        latency_ms=int((time.monotonic() - started) * 1000),
                        sources=sources,
                    )
                except Exception as exc:
                    logger.warning("Gemini model %s failed: %s", model_name, exc)

        if self.cfg.nvidia_api_key and not parts:
            try:
                resp = requests.post(
                    "https://integrate.api.nvidia.com/v1/chat/completions",
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {self.cfg.nvidia_api_key}",
                    },
                    json={
                        "model": self.cfg.nvidia_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.3,
                        "max_tokens": 2048,
                    },
                    timeout=timeout_seconds,
                )
                resp.raise_for_status()
                body = resp.json()
                msg = ((body.get("choices") or [{}])[0]).get("message") or {}
                text = str(msg.get("content") or "").strip()
                if text:
                    usage_raw = body.get("usage") or {}
                    return ModelGenerationResult(
                        text=text,
                        provider="nvidia_nim",
                        model_version=self.cfg.nvidia_model,
                        token_usage={
                            "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
                            "output_tokens": int(usage_raw.get("completion_tokens") or 0),
                            "total_tokens": int(usage_raw.get("total_tokens") or 0),
                        },
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )
            except Exception as exc:
                logger.warning("NVIDIA NIM fallback failed: %s", exc)

        # Final fallback to existing Study Coach API
        resp = requests.post(
            f"{self.cfg.coach_api_base}/ai/demo-chat",
            json={"message": prompt},
            timeout=timeout_seconds,
            headers={"Content-Type": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()
        raw_reply = (data.get("data") or {}).get("reply") or data.get("reply") or ""
        return ModelGenerationResult(
            text=str(raw_reply).strip(),
            provider="study_coach_api",
            model_version="demo-chat",
            latency_ms=int((time.monotonic() - started) * 1000),
        )
