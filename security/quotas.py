"""Daily freemium-ready per-user usage quota enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import threading
import uuid

from sqlalchemy.orm import Session

from config import AppConfig
from database.repository import get_or_create_daily_quota
from database.models import utcnow


class QuotaExceededError(RuntimeError):
    """Raised when a user exceeds their daily feature quota."""


@dataclass(frozen=True)
class QuotaCheckResult:
    allowed: bool
    feature: str
    used: int
    limit: int
    reason: str = ""


_MEM_QUOTA_LOCK = threading.Lock()
_MEM_QUOTAS: dict[tuple[str, date, str], int] = {}


def reset_in_memory_quotas() -> None:
    with _MEM_QUOTA_LOCK:
        _MEM_QUOTAS.clear()


def _plan_multiplier(plan: str) -> int:
    normalized = (plan or "free").strip().lower()
    if normalized in {"pro", "premium", "scholar"}:
        return 5
    if normalized in {"plus", "starter"}:
        return 2
    return 1


def _feature_limit(feature: str, plan: str, cfg: AppConfig) -> int:
    mult = _plan_multiplier(plan)
    base_map = {
        "ai": cfg.daily_ai_limit_free,
        "pdf": cfg.daily_pdf_limit_free,
        "image": cfg.daily_image_limit_free,
        "voice": cfg.daily_voice_limit_free,
    }
    return base_map.get(feature, cfg.daily_ai_limit_free) * mult


def check_and_consume_quota(
    *,
    feature: str,
    user_id: uuid.UUID | None = None,
    actor_key: str = "",
    plan: str = "free",
    session: Session | None = None,
    config: AppConfig | None = None,
    consume: bool = True,
) -> QuotaCheckResult:
    """Verify and optionally increment daily usage quota for ai, pdf, image, or voice."""
    cfg = config or AppConfig.from_env()
    limit = _feature_limit(feature, plan, cfg)

    field_map = {
        "ai": "ai_requests",
        "pdf": "pdf_generations",
        "image": "image_searches",
        "voice": "voice_requests",
    }
    col_name = field_map.get(feature, "ai_requests")

    if session is not None and user_id is not None:
        quota = get_or_create_daily_quota(session, user_id=user_id)
        current = int(getattr(quota, col_name) or 0)
        if current >= limit:
            return QuotaCheckResult(
                allowed=False,
                feature=feature,
                used=current,
                limit=limit,
                reason=f"Daily {feature.upper()} limit ({limit}/day on {plan} plan) reached.",
            )
        if consume:
            setattr(quota, col_name, current + 1)
            session.flush()
            current += 1
        return QuotaCheckResult(allowed=True, feature=feature, used=current, limit=limit)

    key_id = str(user_id or actor_key or "anonymous")
    today = utcnow().date()
    with _MEM_QUOTA_LOCK:
        k = (key_id, today, feature)
        current = _MEM_QUOTAS.get(k, 0)
        if current >= limit:
            return QuotaCheckResult(
                allowed=False,
                feature=feature,
                used=current,
                limit=limit,
                reason=f"Daily {feature.upper()} limit ({limit}/day on {plan} plan) reached.",
            )
        if consume:
            current += 1
            _MEM_QUOTAS[k] = current
        return QuotaCheckResult(allowed=True, feature=feature, used=current, limit=limit)
