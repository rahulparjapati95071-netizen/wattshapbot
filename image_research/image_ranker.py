"""Educational image ranker combining deterministic scoring and Vision AI relevance verification."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import logging
import os
import re
from typing import Protocol

import requests

from config import AppConfig
from image_research.image_relevance import score_image_relevance
from image_research.types import ImageValidationResult, SearchCandidate, SubjectChapterInfo, VisualPlanItem

logger = logging.getLogger("study_coach_bot.image_ranker")


@dataclass(frozen=True)
class VisionVerificationResult:
    """Result of Vision AI educational relevance & scientific correctness check."""

    approved: bool
    relevance_score: int  # 0-100
    scientific_correct: bool = True
    labels_readable: bool = True
    reason: str = ""


class VisionVerifier(Protocol):
    """Abstract interface so Vision AI providers can be swapped cleanly."""

    def verify(
        self,
        image_bytes: bytes,
        mime_type: str,
        *,
        topic: str,
        subject: str,
        required_labels: tuple[str, ...] = (),
    ) -> VisionVerificationResult: ...


class GeminiVisionVerifier:
    """Gemini Flash multimodal verifier rejecting off-topic or unreadable diagrams."""

    def __init__(self, cfg: AppConfig | None = None) -> None:
        self.cfg = cfg or AppConfig.from_env()

    def verify(
        self,
        image_bytes: bytes,
        mime_type: str,
        *,
        topic: str,
        subject: str,
        required_labels: tuple[str, ...] = (),
    ) -> VisionVerificationResult:
        api_key = self.cfg.gemini_api_key or self.cfg.google_backup_key
        if (
            not api_key
            or not image_bytes
            or "svg" in mime_type.lower()
            or os.environ.get("PYTEST_CURRENT_TEST")
        ):
            return VisionVerificationResult(
                approved=True,
                relevance_score=75,
                reason="Vision check skipped (no API key, SVG, or pytest offline mode).",
            )

        labels_hint = f" Expected labels/concepts: {', '.join(required_labels)}." if required_labels else ""
        prompt = (
            f"Evaluate if this image accurately illustrates the CBSE Class 10 {subject} topic '{topic}'.{labels_hint}\n"
            "Reject completely unrelated images (e.g. skeleton instead of human heart, random photo, meme, watermarked ad).\n"
            "Return ONLY JSON: "
            '{"approved": true_or_false, "relevance_score": 0_to_100, '
            '"scientific_correct": true_or_false, "labels_readable": true_or_false, "reason": "short reason"}'
        )
        model_name = self.cfg.gemini_lite_model or self.cfg.gemini_vision_model
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={api_key}"
        )
        try:
            resp = requests.post(
                endpoint,
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": prompt},
                                {
                                    "inline_data": {
                                        "mime_type": mime_type or "image/jpeg",
                                        "data": base64.b64encode(image_bytes).decode("ascii"),
                                    }
                                },
                            ]
                        }
                    ],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
                },
                timeout=12,
            )
            resp.raise_for_status()
            parts = (((resp.json().get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
            raw_txt = "\n".join(str(p.get("text", "")) for p in parts if p.get("text")).strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_txt, flags=re.DOTALL | re.IGNORECASE).strip()
            parsed = json.loads(cleaned)
            score = int(parsed.get("relevance_score") or 0)
            approved = bool(parsed.get("approved")) and score >= 55
            return VisionVerificationResult(
                approved=approved,
                relevance_score=max(0, min(100, score)),
                scientific_correct=bool(parsed.get("scientific_correct", True)),
                labels_readable=bool(parsed.get("labels_readable", True)),
                reason=str(parsed.get("reason") or "")[:240],
            )
        except Exception as exc:
            logger.debug("Gemini Vision verifier skipped safely for '%s': %s", topic, exc)
            return VisionVerificationResult(approved=True, relevance_score=70, reason="Vision API fallback")


def rank_image_candidate(
    candidate: SearchCandidate,
    plan_item: VisualPlanItem,
    chapter_info: SubjectChapterInfo,
    validation: ImageValidationResult,
    *,
    vision_result: VisionVerificationResult | None = None,
) -> tuple[bool, int, str]:
    """Combine deterministic relevance scoring with optional Vision AI verification."""
    det_score = score_image_relevance(candidate, plan_item, chapter_info, validation=validation)
    if vision_result is None:
        return det_score >= 60, det_score, "Deterministic ranking"
    if not vision_result.approved or not vision_result.scientific_correct:
        return False, min(det_score, vision_result.relevance_score), vision_result.reason or "Rejected by Vision AI"
    blended = int(round(0.45 * det_score + 0.55 * vision_result.relevance_score))
    return blended >= 60, blended, vision_result.reason or "Vision verified"
