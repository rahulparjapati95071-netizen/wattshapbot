"""PostgreSQL + pgvector storage operations with SQLite compatibility."""

from __future__ import annotations

import math
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import cast, func, select, text
from sqlalchemy.orm import Session

from database.models import EmbeddingMetadata, KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from rag.embeddings import EMBEDDING_DIMENSIONS


def cosine_similarity(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def ensure_embedding_metadata(session: Session, *, provider: str, model_name: str, dimensions: int = EMBEDDING_DIMENSIONS) -> None:
    existing = session.scalar(
        select(EmbeddingMetadata).where(
            EmbeddingMetadata.provider == provider,
            EmbeddingMetadata.model_name == model_name,
        )
    )
    if existing is None:
        session.add(EmbeddingMetadata(provider=provider, model_name=model_name, dimensions=dimensions, is_active=True))
        session.flush()


def query_vector_and_fts(
    session: Session,
    *,
    query_text: str,
    query_embedding: list[float],
    subject: str = "",
    chapter: str = "",
    class_level: str = "Class 10",
    limit: int = 20,
) -> list[tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource, float, float]]:
    """Query candidate chunks with pgvector cosine + FTS on PostgreSQL, or portable Python scoring on SQLite."""
    dialect = session.bind.dialect.name if session.bind is not None else "sqlite"

    stmt = (
        select(KnowledgeChunk, KnowledgeDocument, KnowledgeSource)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeSource, KnowledgeDocument.source_id == KnowledgeSource.id)
    )
    if subject:
        stmt = stmt.where(func.lower(KnowledgeDocument.subject) == subject.strip().lower())
    if chapter:
        stmt = stmt.where(func.lower(KnowledgeDocument.chapter).contains(chapter.strip().lower()))
    if class_level:
        stmt = stmt.where(KnowledgeDocument.class_level == class_level)

    if dialect == "postgresql":
        vec_col = cast(KnowledgeChunk.embedding, Vector(EMBEDDING_DIMENSIONS))
        dist_expr = vec_col.cosine_distance(query_embedding)
        fts_expr = func.ts_rank(
            func.coalesce(KnowledgeChunk.search_tsv, func.to_tsvector("english", KnowledgeChunk.content)),
            func.plainto_tsquery("english", query_text),
        )
        pg_stmt = (
            stmt.add_columns((1.0 - dist_expr).label("vec_sim"), fts_expr.label("fts_score"))
            .order_by(dist_expr.asc())
            .limit(max(1, limit))
        )
        rows = session.execute(pg_stmt).all()
        return [(c, d, s, float(v or 0.0), float(f or 0.0)) for c, d, s, v, f in rows]

    # Portable SQLite fallback
    q_terms = {t.lower() for t in query_text.split() if len(t) > 2}
    rows = session.execute(stmt).all()
    scored: list[tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource, float, float]] = []
    for chunk, doc, src in rows:
        emb = chunk.embedding if isinstance(chunk.embedding, list) else None
        vec_sim = cosine_similarity(query_embedding, emb)
        low_content = f"{chunk.heading} {chunk.content}".lower()
        fts = (sum(1 for t in q_terms if t in low_content) / max(1, len(q_terms))) if q_terms else 0.0
        scored.append((chunk, doc, src, vec_sim, fts))
    scored.sort(key=lambda item: (0.65 * item[3] + 0.35 * item[4]), reverse=True)
    return scored[:limit]
