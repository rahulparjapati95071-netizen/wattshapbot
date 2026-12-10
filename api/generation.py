"""Notes, PDF generation, job polling, and object-authorized document retrieval APIs."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_engine.content_generator import generate_structured_chapter
from api.deps import db_session_dep, get_cfg, get_current_user
from api.schemas import GenerateNotesRequest, GeneratePdfRequest
from config import AppConfig
from database.models import GenerationJob, User
from database.repository import get_generated_document_for_user
from jobs.storage import get_storage_adapter
from jobs.tasks import create_job_record, generate_pdf_job_task
from rag.context_builder import build_grounded_context
from rag.retriever import hybrid_retrieve
from security.quotas import check_and_consume_quota

router = APIRouter(tags=["generation"])


@router.post("/notes/generate")
def generate_notes(
    body: GenerateNotesRequest,
    user: User = Depends(get_current_user),
    cfg: AppConfig = Depends(get_cfg),
    session: Session = Depends(db_session_dep),
) -> dict:
    qres = check_and_consume_quota(
        feature="ai",
        user_id=user.id,
        plan=user.subscription_plan,
        session=session,
        config=cfg,
    )
    if not qres.allowed:
        raise HTTPException(status_code=429, detail=qres.reason)

    rag_ctx = ""
    if body.use_rag:
        hits = hybrid_retrieve(session, body.topic, subject=body.subject, top_k=4, min_score=0.15)
        rag_ctx = build_grounded_context(hits)

    schema, prompt_ver, model_ver = generate_structured_chapter(
        body.topic,
        subject=body.subject,
        language=body.language,
        rag_context=rag_ctx,
        cfg=cfg,
    )
    if schema is None:
        raise HTTPException(status_code=502, detail="Could not generate structured notes.")
    return {
        "prompt_version": prompt_ver,
        "model_version": model_ver,
        "notes": schema.model_dump(),
    }


@router.post("/pdf/generate")
def trigger_pdf_generation(
    body: GeneratePdfRequest,
    user: User = Depends(get_current_user),
    cfg: AppConfig = Depends(get_cfg),
    session: Session = Depends(db_session_dep),
) -> dict:
    qres = check_and_consume_quota(
        feature="pdf",
        user_id=user.id,
        plan=user.subscription_plan,
        session=session,
        config=cfg,
    )
    if not qres.allowed:
        raise HTTPException(status_code=429, detail=qres.reason)

    job_id, _ = create_job_record(
        job_type="pdf",
        user_id=user.id,
        input_payload={"topic": body.topic},
        cfg=cfg,
        session=session,
    )
    session.commit()
    task = generate_pdf_job_task.delay(
        topic=body.topic,
        user_id_str=str(user.id),
        job_id_str=str(job_id) if job_id else "",
        source_context=body.source_context,
        enable_web_search=body.enable_web_search,
    )
    return {
        "job_id": str(job_id) if job_id else "",
        "celery_task_id": str(task.id),
        "status": "queued",
    }


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid job ID.") from exc

    job = session.scalar(
        select(GenerationJob).where(
            GenerationJob.id == job_uuid,
            GenerationJob.user_id == user.id,
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {
        "id": str(job.id),
        "job_type": job.job_type,
        "status": job.status,
        "progress_stage": job.progress_stage,
        "retries": job.retries,
        "error_message": job.error_message,
        "result_document_id": str(job.result_document_id) if job.result_document_id else None,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
    }


@router.get("/documents/{document_id}")
def get_document_details(
    document_id: str,
    user: User = Depends(get_current_user),
    cfg: AppConfig = Depends(get_cfg),
    session: Session = Depends(db_session_dep),
) -> dict:
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid document ID.") from exc

    doc = get_generated_document_for_user(session, document_id=doc_uuid, user_id=user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    download_url = ""
    if doc.storage_path:
        storage = get_storage_adapter(cfg)
        download_url = storage.get_download_url(doc.storage_path, expires_seconds=900)

    return {
        "id": str(doc.id),
        "title": doc.title,
        "subject": doc.subject,
        "chapter": doc.chapter,
        "document_type": doc.document_type,
        "generation_status": doc.generation_status,
        "page_count": doc.page_count,
        "file_hash": doc.file_hash,
        "download_url": download_url,
        "created_at": doc.created_at.isoformat(),
    }
