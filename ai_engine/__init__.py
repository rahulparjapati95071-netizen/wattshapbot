"""Centralized AI orchestration engine for CBSE Class 10 AI Study Coach."""

from __future__ import annotations

from ai_engine.answer_validator import enforce_pyq_honesty, validate_response
from ai_engine.chapter_detector import detect_chapter_info
from ai_engine.content_generator import generate_structured_chapter, structured_chapter_to_study_document
from ai_engine.intent_classifier import classify_intent
from ai_engine.model_router import ModelGenerationResult, ModelRouter
from ai_engine.prompt_manager import get_prompt_template
from ai_engine.response_formatter import format_response
from ai_engine.schemas import StructuredStudyChapterSchema, VisualRequirementSchema
from ai_engine.subject_classifier import classify_subject

__all__ = [
    "ModelGenerationResult",
    "ModelRouter",
    "StructuredStudyChapterSchema",
    "VisualRequirementSchema",
    "classify_intent",
    "classify_subject",
    "detect_chapter_info",
    "enforce_pyq_honesty",
    "format_response",
    "generate_structured_chapter",
    "get_prompt_template",
    "structured_chapter_to_study_document",
    "validate_response",
]
