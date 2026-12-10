"""RAG query and knowledge source listing APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import db_session_dep, get_cfg, get_current_user
from api.schemas import RagQueryRequest
from config import AppConfig
from database.models import KnowledgeSource, User
from rag.rag_pipeline import answer_with_rag

router = APIRouter(tags=["rag"])


@router.post("/rag/query")
def rag_query(
    body: RagQueryRequest,
    _user: User = Depends(get_current_user),
    cfg: AppConfig = Depends(get_cfg),
    session: Session = Depends(db_session_dep),
) -> dict:
    res = answer_with_rag(
        session,
        body.question,
        subject=body.subject,
        chapter=body.chapter,
        top_k=body.top_k,
        strict_grounding=body.strict_grounding,
        cfg=cfg,
    )
    return {
        "answer": res.answer,
        "grounded": res.grounded,
        "model_version": res.model_version,
        "citations": [
            {
                "index": c.index,
                "title": c.title,
                "source_name": c.source_name,
                "chapter": c.chapter,
                "page_number": c.page_number,
                "source_url": c.source_url,
            }
            for c in res.citations
        ],
    }


@router.get("/knowledge/sources")
def list_knowledge_sources(
    _user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    rows = list(session.scalars(select(KnowledgeSource).order_by(KnowledgeSource.created_at.desc())))
    return {
        "sources": [
            {
                "id": str(s.id),
                "name": s.name,
                "source_type": s.source_type,
                "licence": s.licence,
                "academic_year": s.academic_year,
                "is_verified": s.is_verified,
            }
            for s in rows
        ]
    }
