"""User registration, profile, history, document listing, quota usage, and data deletion APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.deps import db_session_dep, get_cfg, get_current_user
from api.schemas import RegisterUserRequest, UpdateUserRequest
from config import AppConfig
from database.models import User
from database.repository import (
    delete_user_account,
    export_user_data,
    get_or_create_daily_quota,
    get_or_create_telegram_user,
    list_conversation_history,
    list_generated_documents_for_user,
    update_user_and_profile,
)
from security.init_data import TelegramInitDataError, verify_telegram_init_data

router = APIRouter(prefix="/users", tags=["users"])


def _serialize_user(user: User) -> dict:
    return {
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
        "profile": {
            "preferred_subjects": user.profile.preferred_subjects if user.profile else [],
            "preferred_difficulty": user.profile.preferred_difficulty if user.profile else "cbse_exam",
            "study_goals": user.profile.study_goals if user.profile else None,
        },
    }


@router.post("/register")
def register_user(
    body: RegisterUserRequest,
    cfg: AppConfig = Depends(get_cfg),
    session: Session = Depends(db_session_dep),
) -> dict:
    tg_uid = body.telegram_user_id
    uname = body.telegram_username
    first_name = body.first_name
    last_name = body.last_name
    lang = body.preferred_language

    if body.init_data.strip():
        try:
            parsed = verify_telegram_init_data(body.init_data, cfg.telegram_bot_token)
            u_obj = parsed.get("user") or {}
            tg_uid = u_obj.get("id")
            uname = u_obj.get("username") or uname
            first_name = u_obj.get("first_name") or first_name
            last_name = u_obj.get("last_name") or last_name
            lang = u_obj.get("language_code") or lang
        except TelegramInitDataError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    elif cfg.is_production:
        raise HTTPException(status_code=401, detail="init_data is required in production.")

    if not isinstance(tg_uid, int):
        raise HTTPException(status_code=400, detail="Valid telegram_user_id is required.")

    user, created = get_or_create_telegram_user(
        session,
        telegram_user_id=tg_uid,
        telegram_username=uname,
        first_name=first_name,
        last_name=last_name,
        preferred_language=lang,
    )
    return {"created": created, "user": _serialize_user(user)}


@router.get("/me")
def get_me(user: User = Depends(get_current_user)) -> dict:
    return _serialize_user(user)


@router.patch("/me")
def patch_me(
    body: UpdateUserRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    updated = update_user_and_profile(session, user, body.model_dump(exclude_none=True))
    return _serialize_user(updated)


@router.get("/me/history")
def get_my_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    items, total = list_conversation_history(session, user_id=user.id, limit=limit, offset=offset)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": str(m.id),
                "message_type": m.message_type,
                "message_text": m.message_text,
                "detected_language": m.detected_language,
                "detected_intent": m.detected_intent,
                "model_provider": m.model_provider,
                "created_at": m.created_at.isoformat(),
            }
            for m in items
        ],
    }


@router.get("/me/documents")
def get_my_documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    items, total = list_generated_documents_for_user(session, user_id=user.id, limit=limit, offset=offset)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": str(d.id),
                "title": d.title,
                "subject": d.subject,
                "chapter": d.chapter,
                "document_type": d.document_type,
                "generation_status": d.generation_status,
                "page_count": d.page_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in items
        ],
    }


@router.get("/me/usage")
def get_my_usage(
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    q = get_or_create_daily_quota(session, user_id=user.id)
    return {
        "quota_date": q.quota_date.isoformat(),
        "subscription_plan": user.subscription_plan,
        "ai_requests": q.ai_requests,
        "pdf_generations": q.pdf_generations,
        "image_searches": q.image_searches,
        "voice_requests": q.voice_requests,
        "tokens_used": q.tokens_used,
        "estimated_cost_usd": q.estimated_cost_usd,
    }


@router.get("/me/export")
def export_my_data(
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    data = export_user_data(session, user_id=user.id)
    if data is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return data


@router.delete("/me/data")
def delete_my_data(
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    deleted = delete_user_account(session, user_id=user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"deleted": True}
