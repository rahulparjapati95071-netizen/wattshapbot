"""Transactional repository layer for users, profiles, quotas, history, documents, and feedback."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
from typing import Any
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.models import (
    ConversationMessage,
    EducationalImage,
    GeneratedDocument,
    GenerationJob,
    StudentFeedback,
    StudentProfile,
    UsageQuota,
    User,
    UserActivity,
    WebhookEvent,
    utcnow,
)


def get_or_create_telegram_user(
    session: Session,
    *,
    telegram_user_id: int,
    telegram_username: str | None = None,
    first_name: str | None = None,
    last_name: str | None = None,
    preferred_language: str | None = None,
) -> tuple[User, bool]:
    """Fetch existing user by unique telegram_user_id or create user + StudentProfile atomically."""
    user = session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))
    now = utcnow()
    if user is not None:
        user.last_active_at = now
        if telegram_username is not None and telegram_username != user.telegram_username:
            user.telegram_username = telegram_username
        if first_name is not None and first_name != user.first_name:
            user.first_name = first_name
        if last_name is not None and last_name != user.last_name:
            user.last_name = last_name
        session.flush()
        return user, False

    full_name = " ".join(p for p in ((first_name or "").strip(), (last_name or "").strip()) if p).strip()
    display_name = full_name or (f"@{telegram_username}" if telegram_username else f"Student {telegram_user_id}")
    lang = (preferred_language or "en").strip() or "en"
    medium = "Hindi" if lang.lower().startswith("hi") else "English"

    try:
        with session.begin_nested():
            user = User(
                telegram_user_id=telegram_user_id,
                telegram_username=(telegram_username or "").strip() or None,
                first_name=(first_name or "").strip() or None,
                last_name=(last_name or "").strip() or None,
                display_name=display_name[:256],
                preferred_language=lang[:32],
                preferred_medium=medium,
                last_active_at=now,
            )
            session.add(user)
            session.flush()
            profile = StudentProfile(
                user_id=user.id,
                class_level=user.class_level,
                board=user.board,
                academic_year=user.academic_session,
                preferred_language=medium,
                preferred_subjects=["Mathematics", "Science", "Social Science"],
            )
            session.add(profile)
            session.flush()
        return user, True
    except IntegrityError:
        existing = session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))
        if existing is None:
            raise
        existing.last_active_at = now
        session.flush()
        return existing, False


def get_user_by_id(session: Session, user_id: uuid.UUID) -> User | None:
    return session.scalar(select(User).where(User.id == user_id))


def get_user_by_telegram_id(session: Session, telegram_user_id: int) -> User | None:
    return session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))


def update_user_and_profile(
    session: Session,
    user: User,
    updates: dict[str, Any],
) -> User:
    """Update allowed user and student_profile attributes safely."""
    user_fields = {
        "display_name",
        "preferred_language",
        "preferred_medium",
        "class_level",
        "board",
        "academic_session",
        "consent_status",
        "data_retention_preferences",
    }
    profile_fields = {
        "class_level",
        "board",
        "academic_year",
        "preferred_subjects",
        "preferred_difficulty",
        "preferred_language",
        "study_goals",
        "learning_preferences",
    }

    for field in user_fields:
        if field in updates and updates[field] is not None:
            setattr(user, field, updates[field])

    if user.profile is None:
        user.profile = StudentProfile(user_id=user.id)
        session.add(user.profile)

    for field in profile_fields:
        if field in updates and updates[field] is not None:
            setattr(user.profile, field, updates[field])

    user.updated_at = utcnow()
    user.profile.updated_at = utcnow()
    session.flush()
    return user


def claim_webhook_event(
    session: Session,
    *,
    platform: str,
    external_update_id: int,
    payload_bytes: bytes,
) -> bool:
    """Persist webhook update ID atomically; return True on first receipt, False on duplicates."""
    digest = hashlib.sha256(payload_bytes or b"").hexdigest()
    try:
        with session.begin_nested():
            evt = WebhookEvent(
                platform=platform,
                external_update_id=external_update_id,
                payload_hash=digest,
                status="accepted",
            )
            session.add(evt)
            session.flush()
        return True
    except IntegrityError:
        return False


def record_user_activity(
    session: Session,
    *,
    user_id: uuid.UUID,
    activity_type: str,
    command: str | None = None,
    subject: str | None = None,
    chapter: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> UserActivity:
    row = UserActivity(
        user_id=user_id,
        activity_type=activity_type[:64],
        command=(command or "")[:64] or None,
        subject=(subject or "")[:64] or None,
        chapter=(chapter or "")[:128] or None,
        meta=metadata or {},
    )
    session.add(row)
    session.flush()
    return row


def save_conversation_message(
    session: Session,
    *,
    user_id: uuid.UUID,
    conversation_id: str,
    message_type: str,
    message_text: str,
    detected_language: str | None = None,
    detected_intent: str | None = None,
    model_provider: str | None = None,
    model_version: str | None = None,
    token_usage: dict[str, Any] | None = None,
    retention_days: int = 30,
) -> ConversationMessage:
    expires_at = (
        utcnow() + timedelta(days=max(1, retention_days))
        if retention_days > 0
        else None
    )
    msg = ConversationMessage(
        user_id=user_id,
        conversation_id=str(conversation_id)[:128],
        message_type=message_type[:32],
        message_text=(message_text or "")[:20000],
        detected_language=(detected_language or "")[:32] or None,
        detected_intent=(detected_intent or "")[:64] or None,
        model_provider=(model_provider or "")[:64] or None,
        model_version=(model_version or "")[:128] or None,
        token_usage=token_usage or {},
        expires_at=expires_at,
    )
    session.add(msg)
    session.flush()
    return msg


def list_conversation_history(
    session: Session,
    *,
    user_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ConversationMessage], int]:
    total = int(
        session.scalar(
            select(func.count(ConversationMessage.id)).where(ConversationMessage.user_id == user_id)
        )
        or 0
    )
    items = list(
        session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.user_id == user_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        )
    )
    return items, total


def purge_expired_messages(session: Session, *, now: datetime | None = None) -> int:
    """Delete conversation messages whose retention expiry timestamp has passed."""
    cutoff = now or utcnow()
    res = session.execute(
        delete(ConversationMessage).where(
            ConversationMessage.expires_at.is_not(None),
            ConversationMessage.expires_at < cutoff,
        )
    )
    return int(res.rowcount or 0)


def create_generated_document(
    session: Session,
    *,
    user_id: uuid.UUID,
    title: str,
    subject: str,
    chapter: str | None = None,
    language: str = "English",
    document_type: str = "Study Notes",
    storage_path: str = "",
    file_hash: str = "",
    generation_status: str = "completed",
    model_version: str | None = None,
    prompt_version: str | None = None,
    page_count: int = 0,
    quality_score: float | None = None,
    validation_report: dict[str, Any] | None = None,
) -> GeneratedDocument:
    doc = GeneratedDocument(
        user_id=user_id,
        title=title[:256],
        subject=subject[:64],
        chapter=(chapter or "")[:128] or None,
        language=language[:32],
        document_type=document_type[:64],
        storage_path=storage_path[:512],
        file_hash=file_hash[:64],
        generation_status=generation_status[:32],
        model_version=model_version,
        prompt_version=prompt_version,
        page_count=page_count,
        quality_score=quality_score,
        validation_report=validation_report or {},
    )
    session.add(doc)
    session.flush()
    return doc


def list_generated_documents_for_user(
    session: Session,
    *,
    user_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[GeneratedDocument], int]:
    total = int(
        session.scalar(
            select(func.count(GeneratedDocument.id)).where(GeneratedDocument.user_id == user_id)
        )
        or 0
    )
    items = list(
        session.scalars(
            select(GeneratedDocument)
            .where(GeneratedDocument.user_id == user_id)
            .order_by(GeneratedDocument.created_at.desc())
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        )
    )
    return items, total


def get_generated_document_for_user(
    session: Session,
    *,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GeneratedDocument | None:
    """Enforce object-level authorization: only return document owned by user_id."""
    return session.scalar(
        select(GeneratedDocument).where(
            GeneratedDocument.id == document_id,
            GeneratedDocument.user_id == user_id,
        )
    )


def get_or_create_daily_quota(
    session: Session,
    *,
    user_id: uuid.UUID,
    quota_date: date | None = None,
) -> UsageQuota:
    target_date = quota_date or utcnow().date()
    row = session.scalar(
        select(UsageQuota).where(
            UsageQuota.user_id == user_id,
            UsageQuota.quota_date == target_date,
        )
    )
    if row is not None:
        return row
    try:
        with session.begin_nested():
            row = UsageQuota(user_id=user_id, quota_date=target_date)
            session.add(row)
            session.flush()
        return row
    except IntegrityError:
        existing = session.scalar(
            select(UsageQuota).where(
                UsageQuota.user_id == user_id,
                UsageQuota.quota_date == target_date,
            )
        )
        if existing is None:
            raise
        return existing


def record_student_feedback(
    session: Session,
    *,
    user_id: uuid.UUID,
    feedback_type: str,
    document_id: uuid.UUID | None = None,
    message_id: uuid.UUID | None = None,
    rating: int | None = None,
    feedback_text: str | None = None,
    error_category: str | None = None,
) -> StudentFeedback:
    fb = StudentFeedback(
        user_id=user_id,
        document_id=document_id,
        message_id=message_id,
        feedback_type=feedback_type[:32],
        rating=rating,
        feedback_text=feedback_text,
        error_category=(error_category or "")[:64] or None,
    )
    session.add(fb)
    session.flush()
    return fb


def export_user_data(session: Session, *, user_id: uuid.UUID) -> dict[str, Any] | None:
    """Export a student's complete account, profile, history, documents, and feedback as JSON."""
    user = get_user_by_id(session, user_id)
    if user is None:
        return None
    messages, _ = list_conversation_history(session, user_id=user.id, limit=100, offset=0)
    docs, _ = list_generated_documents_for_user(session, user_id=user.id, limit=100, offset=0)
    activities = list(
        session.scalars(
            select(UserActivity)
            .where(UserActivity.user_id == user.id)
            .order_by(UserActivity.created_at.desc())
            .limit(100)
        )
    )
    feedbacks = list(
        session.scalars(
            select(StudentFeedback)
            .where(StudentFeedback.user_id == user.id)
            .order_by(StudentFeedback.created_at.desc())
            .limit(100)
        )
    )
    return {
        "user": {
            "id": str(user.id),
            "telegram_user_id": user.telegram_user_id,
            "telegram_username": user.telegram_username,
            "display_name": user.display_name,
            "preferred_language": user.preferred_language,
            "preferred_medium": user.preferred_medium,
            "class_level": user.class_level,
            "board": user.board,
            "academic_session": user.academic_session,
            "subscription_plan": user.subscription_plan,
            "created_at": user.created_at.isoformat(),
        },
        "profile": {
            "preferred_subjects": user.profile.preferred_subjects if user.profile else [],
            "preferred_difficulty": user.profile.preferred_difficulty if user.profile else "cbse_exam",
            "study_goals": user.profile.study_goals if user.profile else None,
        },
        "documents": [
            {
                "id": str(d.id),
                "title": d.title,
                "subject": d.subject,
                "chapter": d.chapter,
                "document_type": d.document_type,
                "page_count": d.page_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
        "messages": [
            {
                "id": str(m.id),
                "message_type": m.message_type,
                "message_text": m.message_text,
                "detected_intent": m.detected_intent,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
        "activities": [
            {
                "id": str(a.id),
                "activity_type": a.activity_type,
                "command": a.command,
                "subject": a.subject,
                "created_at": a.created_at.isoformat(),
            }
            for a in activities
        ],
        "feedback": [
            {
                "id": str(f.id),
                "feedback_type": f.feedback_type,
                "rating": f.rating,
                "error_category": f.error_category,
                "created_at": f.created_at.isoformat(),
            }
            for f in feedbacks
        ],
    }


def delete_user_account(session: Session, *, user_id: uuid.UUID) -> bool:
    """Permanently delete a user and cascade all profile, activity, history, document, and quota rows."""
    user = get_user_by_id(session, user_id)
    if user is None:
        return False
    session.delete(user)
    session.flush()
    return True
