"""PostgreSQL + pgvector database package (SQLAlchemy 2.x models, session, repository)."""

from __future__ import annotations

from database.models import (
    Base,
    ConversationMessage,
    EducationalImage,
    EmbeddingMetadata,
    GeneratedDocument,
    GenerationJob,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
    ModelEvaluation,
    PromptVersion,
    StudentFeedback,
    StudentProfile,
    Subscription,
    SystemMetric,
    UsageQuota,
    User,
    UserActivity,
    WebhookEvent,
)
from database.session import check_database_health, get_db_session, get_engine, init_database, reset_engine

__all__ = [
    "Base",
    "ConversationMessage",
    "EducationalImage",
    "EmbeddingMetadata",
    "GeneratedDocument",
    "GenerationJob",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "KnowledgeSource",
    "ModelEvaluation",
    "PromptVersion",
    "StudentFeedback",
    "StudentProfile",
    "Subscription",
    "SystemMetric",
    "UsageQuota",
    "User",
    "UserActivity",
    "WebhookEvent",
    "check_database_health",
    "get_db_session",
    "get_engine",
    "init_database",
    "reset_engine",
]
