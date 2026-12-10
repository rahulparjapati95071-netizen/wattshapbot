"""Protected admin analytics and ML evaluation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.deps import db_session_dep, require_admin
from database.models import (
    EducationalImage,
    GeneratedDocument,
    GenerationJob,
    KnowledgeChunk,
    ModelEvaluation,
    User,
)
from ml_engine.feedback_processor import summarize_verified_feedback

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/metrics")
def get_admin_metrics(session: Session = Depends(db_session_dep)) -> dict:
    fb_summary = summarize_verified_feedback(session)
    return {
        "users_total": int(session.scalar(select(func.count(User.id))) or 0),
        "documents_total": int(session.scalar(select(func.count(GeneratedDocument.id))) or 0),
        "jobs_total": int(session.scalar(select(func.count(GenerationJob.id))) or 0),
        "educational_images_total": int(session.scalar(select(func.count(EducationalImage.id))) or 0),
        "knowledge_chunks_total": int(session.scalar(select(func.count(KnowledgeChunk.id))) or 0),
        "feedback": {
            "total": fb_summary.total_count,
            "verified": fb_summary.verified_count,
            "average_rating": fb_summary.average_rating,
            "categories": fb_summary.category_counts,
        },
    }


@router.get("/evaluations")
def get_admin_evaluations(session: Session = Depends(db_session_dep)) -> dict:
    rows = list(session.scalars(select(ModelEvaluation).order_by(ModelEvaluation.created_at.desc()).limit(50)))
    return {
        "evaluations": [
            {
                "id": str(e.id),
                "model_name": e.model_name,
                "model_version": e.model_version,
                "evaluation_type": e.evaluation_type,
                "dataset_version": e.dataset_version,
                "accuracy_score": e.accuracy_score,
                "factuality_score": e.factuality_score,
                "retrieval_score": e.retrieval_score,
                "image_relevance_score": e.image_relevance_score,
                "pdf_quality_score": e.pdf_quality_score,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }
