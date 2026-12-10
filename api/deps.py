"""Authentication, current-user resolution, and admin authorization dependencies."""

from __future__ import annotations

from typing import Iterator

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from config import AppConfig
from database.models import User
from database.repository import get_or_create_telegram_user, get_user_by_telegram_id
from database.session import get_db_session
from security.auth import verify_admin_api_key
from security.init_data import TelegramInitDataError, verify_telegram_init_data


def get_cfg() -> AppConfig:
    return AppConfig.from_env()


def db_session_dep(cfg: AppConfig = Depends(get_cfg)) -> Iterator[Session]:
    if not cfg.database_configured:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    with get_db_session(cfg.database_url) as session:
        yield session


def get_current_user(
    x_telegram_init_data: str = Header(default="", alias="X-Telegram-Init-Data"),
    x_telegram_user_id: str = Header(default="", alias="X-Telegram-User-Id"),
    x_internal_key: str = Header(default="", alias="X-Internal-Api-Key"),
    cfg: AppConfig = Depends(get_cfg),
    session: Session = Depends(db_session_dep),
) -> User:
    """Resolve authenticated student via Telegram initData HMAC (or verified internal key)."""
    tg_uid: int | None = None

    if x_telegram_init_data.strip():
        try:
            parsed = verify_telegram_init_data(x_telegram_init_data, cfg.telegram_bot_token)
            raw_id = (parsed.get("user") or {}).get("id")
            if isinstance(raw_id, int):
                tg_uid = raw_id
        except TelegramInitDataError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    elif x_telegram_user_id.strip():
        if cfg.is_production and not verify_admin_api_key(x_internal_key, cfg.admin_api_key):
            raise HTTPException(status_code=401, detail="Telegram initData or internal auth required.")
        try:
            tg_uid = int(x_telegram_user_id.strip())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid X-Telegram-User-Id header.") from exc

    if tg_uid is None:
        raise HTTPException(status_code=401, detail="Authentication required.")

    user = get_user_by_telegram_id(session, tg_uid)
    if user is None:
        user, _ = get_or_create_telegram_user(session, telegram_user_id=tg_uid)
    return user


def require_admin(
    x_admin_key: str = Header(default="", alias="X-Admin-Key"),
    cfg: AppConfig = Depends(get_cfg),
) -> None:
    if not verify_admin_api_key(x_admin_key, cfg.admin_api_key):
        raise HTTPException(status_code=403, detail="Admin authorization failed.")
