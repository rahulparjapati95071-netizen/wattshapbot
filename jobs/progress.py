"""Job progress stage tracking for Telegram UX and persistent generation_jobs."""

from __future__ import annotations

import logging
from typing import Callable
import uuid

from sqlalchemy import select

from config import AppConfig
from database.models import GenerationJob, utcnow
from database.session import get_db_session

logger = logging.getLogger("study_coach_bot.progress")

PDF_PROGRESS_STAGES: tuple[str, ...] = (
    "Understanding request",
    "Preparing notes",
    "Researching diagrams",
    "Checking educational accuracy",
    "Designing PDF",
    "Validating PDF",
    "Sending document",
)


def update_job_progress(
    stage: str,
    *,
    job_id: uuid.UUID | None = None,
    status: str | None = None,
    cfg: AppConfig | None = None,
    telegram_notifier: Callable[[str], None] | None = None,
) -> None:
    """Persist job progress stage to DB and forward concise status text to Telegram if provided."""
    active_cfg = cfg or AppConfig.from_env()
    if job_id is not None and active_cfg.database_configured:
        try:
            with get_db_session(active_cfg.database_url) as session:
                job = session.scalar(select(GenerationJob).where(GenerationJob.id == job_id))
                if job is not None:
                    job.progress_stage = stage[:128]
                    if status:
                        job.status = status[:32]
                    job.updated_at = utcnow()
        except Exception:
            logger.debug("Failed updating GenerationJob progress for %s", job_id, exc_info=True)

    if callable(telegram_notifier):
        try:
            telegram_notifier(f"{stage}...")
        except Exception:
            pass
