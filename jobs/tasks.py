"""Durable Celery tasks with retries, exponential backoff, idempotency, and job persistence."""

from __future__ import annotations

from dataclasses import asdict
import logging
from typing import Any
import uuid

from sqlalchemy import select

from config import AppConfig
from database.models import GenerationJob, utcnow
from database.repository import create_generated_document
from database.session import get_db_session
from jobs.celery_app import celery_app
from jobs.progress import update_job_progress
from jobs.storage import get_storage_adapter

logger = logging.getLogger("study_coach_bot.jobs")


def create_job_record(
    *,
    job_type: str,
    user_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
    input_payload: dict[str, Any] | None = None,
    cfg: AppConfig | None = None,
    session: Any | None = None,
) -> tuple[uuid.UUID | None, bool]:
    """Create or retrieve an existing GenerationJob by idempotency_key. Returns (job_id, is_new)."""
    active_cfg = cfg or AppConfig.from_env()
    if not active_cfg.database_configured and session is None:
        return None, True

    def _create_in_session(sess: Any) -> tuple[uuid.UUID | None, bool]:
        if idempotency_key:
            existing = sess.scalar(
                select(GenerationJob).where(GenerationJob.idempotency_key == idempotency_key)
            )
            if existing is not None:
                return existing.id, False

        job = GenerationJob(
            user_id=user_id,
            job_type=job_type[:64],
            status="queued",
            progress_stage="Understanding request",
            idempotency_key=idempotency_key,
            input_payload=input_payload or {},
        )
        sess.add(job)
        sess.flush()
        return job.id, True

    if session is not None:
        return _create_in_session(session)

    with get_db_session(active_cfg.database_url) as new_sess:
        return _create_in_session(new_sess)


def _mark_job_status(
    job_id: uuid.UUID | None,
    *,
    status: str,
    progress_stage: str | None = None,
    retries: int | None = None,
    error_message: str | None = None,
    result_document_id: uuid.UUID | None = None,
    celery_task_id: str | None = None,
    cfg: AppConfig | None = None,
) -> None:
    active_cfg = cfg or AppConfig.from_env()
    if job_id is None or not active_cfg.database_configured:
        return
    with get_db_session(active_cfg.database_url) as session:
        job = session.scalar(select(GenerationJob).where(GenerationJob.id == job_id))
        if job is None:
            return
        job.status = status[:32]
        if progress_stage:
            job.progress_stage = progress_stage[:128]
        if retries is not None:
            job.retries = retries
        if error_message is not None:
            job.error_message = error_message[:2000]
        if result_document_id is not None:
            job.result_document_id = result_document_id
        if celery_task_id:
            job.celery_task_id = celery_task_id
        job.updated_at = utcnow()


@celery_app.task(
    bind=True,
    name="study_coach.process_telegram_event",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=3,
)
def process_telegram_event_task(self: Any, event_dict: dict[str, Any], job_id_str: str = "") -> dict[str, Any]:
    """Execute a TelegramEvent durably in a Celery worker with retry & job tracking."""
    from telegram_bot import TelegramEvent, handle_telegram_event

    cfg = AppConfig.from_env()
    job_uuid = uuid.UUID(job_id_str) if job_id_str else None
    retries = int(getattr(self.request, "retries", 0) or 0)
    task_id = str(getattr(self.request, "id", "") or "")

    _mark_job_status(
        job_uuid,
        status="running",
        progress_stage="Understanding request",
        retries=retries,
        celery_task_id=task_id,
        cfg=cfg,
    )

    try:
        event = TelegramEvent(**event_dict)
        handle_telegram_event(event)
        _mark_job_status(job_uuid, status="completed", progress_stage="Completed", retries=retries, cfg=cfg)
        return {"status": "completed", "job_id": job_id_str}
    except Exception as exc:
        _mark_job_status(
            job_uuid,
            status="retrying" if retries < 3 else "failed",
            retries=retries,
            error_message=str(exc),
            cfg=cfg,
        )
        raise


@celery_app.task(
    bind=True,
    name="study_coach.generate_pdf",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=2,
)
def generate_pdf_job_task(
    self: Any,
    *,
    topic: str,
    user_id_str: str = "",
    job_id_str: str = "",
    source_context: str = "",
    enable_web_search: bool = True,
) -> dict[str, Any]:
    """Generate, validate, and persist a study PDF via StorageAdapter + database metadata."""
    from coach_client import CoachSettings, generate_study_pdf

    cfg = AppConfig.from_env()
    settings = CoachSettings.from_env()
    job_uuid = uuid.UUID(job_id_str) if job_id_str else None
    user_uuid = uuid.UUID(user_id_str) if user_id_str else None
    retries = int(getattr(self.request, "retries", 0) or 0)
    task_id = str(getattr(self.request, "id", "") or "")

    _mark_job_status(
        job_uuid,
        status="running",
        progress_stage="Preparing notes",
        retries=retries,
        celery_task_id=task_id,
        cfg=cfg,
    )

    try:
        def _progress(msg: str) -> None:
            update_job_progress(msg.rstrip("."), job_id=job_uuid, cfg=cfg)

        from pdf_engine.core.pdf_validator import validate_chapter_pdf_quality

        pdf_bytes, filename = generate_study_pdf(
            topic,
            settings,
            source_context=source_context,
            progress_callback=_progress,
            enable_web_search=enable_web_search,
        )
        validation = validate_chapter_pdf_quality(pdf_bytes)

        storage = get_storage_adapter(cfg)
        prefix = f"pdfs/{user_id_str or 'shared'}"
        stored = storage.save_bytes(f"{prefix}/{filename}", pdf_bytes, content_type="application/pdf")

        doc_id: uuid.UUID | None = None
        if cfg.database_configured and user_uuid is not None:
            with get_db_session(cfg.database_url) as session:
                doc = create_generated_document(
                    session,
                    user_id=user_uuid,
                    title=topic,
                    subject="CBSE Class 10",
                    storage_path=stored.storage_path,
                    file_hash=stored.file_hash,
                    generation_status="completed",
                    page_count=validation.page_count,
                    quality_score=validation.details.get("quality_score"),
                    validation_report=validation.to_dict(),
                )
                doc_id = doc.id

        _mark_job_status(
            job_uuid,
            status="completed",
            progress_stage="Sending document",
            result_document_id=doc_id,
            cfg=cfg,
        )
        return {
            "status": "completed",
            "filename": filename,
            "storage_path": stored.storage_path,
            "file_hash": stored.file_hash,
            "document_id": str(doc_id) if doc_id else "",
        }
    except Exception as exc:
        _mark_job_status(
            job_uuid,
            status="retrying" if retries < 2 else "failed",
            retries=retries,
            error_message=str(exc),
            cfg=cfg,
        )
        raise


def enqueue_telegram_event(event: Any) -> str | None:
    """Persist job metadata and enqueue TelegramEvent to Celery when REDIS_URL is configured."""
    cfg = AppConfig.from_env()
    idem = f"tg_upd:{event.update_id}" if getattr(event, "update_id", None) is not None else None
    job_id, is_new = create_job_record(
        job_type=f"telegram_{event.event_type}",
        idempotency_key=idem,
        input_payload={"chat_id": event.chat_id, "event_type": event.event_type},
        cfg=cfg,
    )
    if not is_new:
        return str(job_id) if job_id else None

    task = process_telegram_event_task.delay(asdict(event), str(job_id) if job_id else "")
    return str(task.id)
