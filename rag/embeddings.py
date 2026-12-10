"""Swappable embedding providers (Gemini Embedding API primary, deterministic offline fallback)."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Protocol

import requests

from config import AppConfig

logger = logging.getLogger("study_coach_bot.embeddings")

EMBEDDING_DIMENSIONS = 768


class EmbeddingProvider(Protocol):
    provider_name: str
    model_name: str
    dimensions: int

    def embed_text(self, text: str) -> list[float]: ...

    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class DeterministicHashEmbeddingProvider:
    """Lightweight hashed n-gram embedding fallback for offline unit tests without API calls."""

    provider_name = "deterministic_hash"
    model_name = "hash-ngram-768"
    dimensions = EMBEDDING_DIMENSIONS

    def embed_text(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = re.findall(r"[a-zA-Z0-9\u0900-\u097f]{2,}", (text or "").lower())
        if not tokens:
            return vec
        bigrams = [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
        for tok in [*tokens, *bigrams]:
            h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest()[:8], 16)
            vec[h % self.dimensions] += 1.0
        return _l2_normalize(vec)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_text(t) for t in texts]


class GeminiEmbeddingProvider:
    """Google Gemini Embedding API provider (768-dimensional vectors for pgvector)."""

    provider_name = "gemini"

    def __init__(self, cfg: AppConfig | None = None) -> None:
        self.cfg = cfg or AppConfig.from_env()
        self.model_name = self.cfg.gemini_embedding_model or "gemini-embedding-001"
        self.dimensions = EMBEDDING_DIMENSIONS
        self._fallback = DeterministicHashEmbeddingProvider()

    def embed_text(self, text: str) -> list[float]:
        api_key = self.cfg.gemini_api_key or self.cfg.google_backup_key
        if not api_key or not (text or "").strip():
            return self._fallback.embed_text(text)

        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:embedContent?key={api_key}"
        )
        try:
            resp = requests.post(
                endpoint,
                json={
                    "model": f"models/{self.model_name}",
                    "content": {"parts": [{"text": text[:8000]}]},
                    "outputDimensionality": self.dimensions,
                },
                timeout=15,
            )
            resp.raise_for_status()
            values = ((resp.json().get("embedding") or {}).get("values")) or []
            if len(values) == self.dimensions:
                return _l2_normalize([float(x) for x in values])
        except Exception as exc:
            logger.debug("Gemini embedding call failed; using deterministic fallback: %s", exc)
        return self._fallback.embed_text(text)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_text(t) for t in texts]


def get_embedding_provider(cfg: AppConfig | None = None, *, prefer_offline: bool = False) -> EmbeddingProvider:
    active_cfg = cfg or AppConfig.from_env()
    if prefer_offline or not (active_cfg.gemini_api_key or active_cfg.google_backup_key):
        return DeterministicHashEmbeddingProvider()
    return GeminiEmbeddingProvider(active_cfg)
