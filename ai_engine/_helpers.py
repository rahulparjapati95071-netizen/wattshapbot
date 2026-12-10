"""Unified CBSE Class 10 intent, subject, chapter, validation, and formatting modules."""

from __future__ import annotations

import re

from answer_validator import ValidationResult, validate_and_clean_answer
from coach_client import extract_image_prompt, extract_pdf_topic, needs_live_web_search
from coach_formatter import format_coach_reply
from image_research.chapter_detector import detect_subject_and_chapter
from image_research.types import SubjectChapterInfo
from subject_engine import QuestionClassification, detect_question_profile


def classify_subject(text: str, reply_context: str = "", has_media: bool = False) -> QuestionClassification:
    """Classify subject, sub-discipline, question type, and language."""
    return detect_question_profile(text, reply_context=reply_context, has_media=has_media)


def detect_chapter_info(topic: str, content_preview: str = "") -> SubjectChapterInfo:
    """Detect CBSE Class 10 subject, sub-discipline, and chapter."""
    return detect_subject_and_chapter(topic, doc=None, content_preview=content_preview)


def classify_intent(text: str, *, has_audio: bool = False, has_image: bool = False) -> str:
    """Classify incoming request into one of the supported educational intents."""
    raw = (text or "").strip()
    low = raw.lower().lstrip("/").split("@", 1)[0]
    if has_audio:
        return "voice_request"
    if extract_pdf_topic(raw) is not None:
        return "pdf_generation"
    if extract_image_prompt(raw) is not None:
        if any(w in low for w in ("diagram", "circuit", "ray", "heart", "nephron", "flowchart")):
            return "diagram_generation"
        return "image_request"
    if low == "pyq" or low.startswith("pyq "):
        return "pyq"
    if low == "quiz" or low.startswith("quiz "):
        return "quiz"
    if low == "notes" or low.startswith("notes "):
        return "notes_generation"
    if low in {"plan", "countdown", "target", "revision"} or "study plan" in low or "timetable" in low:
        return "study_planning"
    if low in {"search", "web"} or low.startswith(("search ", "web ")) or needs_live_web_search(raw):
        return "web_research"
    if has_image:
        return "homework_solving"
    return "general_doubt"


_FABRICATED_PYQ_RE = re.compile(
    r"\b(?:CBSE\s+(?:Board\s+)?20(?:1\d|2[0-6])(?:\s+Set\s*[-\dA-Z]+)?)\b",
    re.IGNORECASE,
)


def enforce_pyq_honesty(text: str, *, verified_source: bool = False) -> str:
    """Ensure AI-generated practice questions are not falsely labeled as official past CBSE PYQs."""
    if verified_source or not text:
        return text
    if _FABRICATED_PYQ_RE.search(text) and "practice question" not in text.lower():
        return (
            f"{text}\n\n"
            "_Note: Unless cited from an official CBSE paper in the Knowledge Base, treat this as an "
            "AI-generated CBSE Class 10 practice question aligned with the board pattern._"
        )
    return text


def validate_response(
    raw_answer: str,
    profile: QuestionClassification,
    *,
    question: str = "",
    verified_source: bool = False,
) -> ValidationResult:
    """Validate, scrub, format, and apply PYQ honesty rules to an AI response."""
    res = validate_and_clean_answer(raw_answer, profile, question=question)
    honest_text = enforce_pyq_honesty(res.cleaned_text, verified_source=verified_source)
    return ValidationResult(ok=res.ok, cleaned_text=honest_text, issues=res.issues)


def format_response(raw_text: str) -> str:
    return format_coach_reply(raw_text)
