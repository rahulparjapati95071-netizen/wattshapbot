"""Pydantic v2 request and response schemas for /api/* endpoints."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class RegisterUserRequest(BaseModel):
    telegram_user_id: int | None = None
    telegram_username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    preferred_language: str = "en"
    init_data: str = ""


class UpdateUserRequest(BaseModel):
    display_name: str | None = None
    preferred_language: str | None = None
    preferred_medium: str | None = None
    class_level: str | None = None
    preferred_subjects: list[str] | None = None
    preferred_difficulty: str | None = None
    study_goals: str | None = None


class GenerateNotesRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=240)
    subject: str = ""
    language: str = "English"
    use_rag: bool = True


class GeneratePdfRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=240)
    source_context: str = ""
    enable_web_search: bool = True


class FeedbackCreateRequest(BaseModel):
    document_id: str | None = None
    message_id: str | None = None
    feedback_type: str = Field(default="thumbs_up", max_length=32)
    rating: int | None = Field(default=None, ge=1, le=5)
    feedback_text: str | None = Field(default=None, max_length=2000)
    error_category: str | None = Field(default=None, max_length=64)


class RagQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    subject: str = ""
    chapter: str = ""
    top_k: int = Field(default=5, ge=1, le=15)
    strict_grounding: bool = True
