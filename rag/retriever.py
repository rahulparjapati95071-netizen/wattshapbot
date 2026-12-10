"""Hybrid RAG retriever combining pgvector cosine similarity, full-text search, and metadata filters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from rag.embeddings import EmbeddingProvider, get_embedding_provider
from rag.vector_store import query_vector_and_fts


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    title: str
    source_name: str
    source_type: str
    source_url: str
    subject: str
    chapter: str
    heading: str
    topic: str
    page_number: int | None
    content: str
    vector_score: float
    fts_score: float
    hybrid_score: float
    metadata: dict[str, Any] = field(default_factory=dict)


def hybrid_retrieve(
    session: Session,
    query: str,
    *,
    subject: str = "",
    chapter: str = "",
    class_level: str = "Class 10",
    top_k: int = 5,
    min_score: float = 0.15,
    embedding_provider: EmbeddingProvider | None = None,
) -> list[RetrievedChunk]:
    """Retrieve and score top-k knowledge chunks via hybrid vector + full-text search."""
    clean_q = (query or "").strip()
    if not clean_q:
        return []

    provider = embedding_provider or get_embedding_provider()
    q_vec = provider.embed_text(clean_q)

    raw_rows = query_vector_and_fts(
        session,
        query_text=clean_q,
        query_embedding=q_vec,
        subject=subject,
        chapter=chapter,
        class_level=class_level,
        limit=max(top_k * 3, 15),
    )

    results: list[RetrievedChunk] = []
    for chunk, doc, src, vec_sim, fts_score in raw_rows:
        hybrid = 0.65 * vec_sim + 0.35 * min(1.0, fts_score)
        if hybrid < min_score:
            continue
        results.append(
            RetrievedChunk(
                chunk_id=str(chunk.id),
                document_id=str(doc.id),
                title=doc.title,
                source_name=src.name,
                source_type=src.source_type,
                source_url=src.url or "",
                subject=doc.subject,
                chapter=doc.chapter,
                heading=chunk.heading,
                topic=chunk.topic,
                page_number=chunk.page_number,
                content=chunk.content,
                vector_score=round(vec_sim, 4),
                fts_score=round(fts_score, 4),
                hybrid_score=round(hybrid, 4),
                metadata=dict(chunk.meta or {}),
            )
        )

    results.sort(key=lambda r: r.hybrid_score, reverse=True)
    return results[:top_k]
