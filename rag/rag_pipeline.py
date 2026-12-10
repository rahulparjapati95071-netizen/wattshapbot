"""End-to-end RAG query, citation attachment, and retrieval evaluation metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from sqlalchemy.orm import Session

from ai_engine.model_router import ModelRouter
from ai_engine.prompt_manager import get_prompt_template
from config import AppConfig
from rag.citation_manager import Citation, build_citations, format_insufficient_context_reply
from rag.context_builder import build_grounded_context
from rag.embeddings import EmbeddingProvider
from rag.reranker import rerank_candidates
from rag.retriever import RetrievedChunk, hybrid_retrieve


@dataclass(frozen=True)
class RagAnswerResult:
    answer: str
    grounded: bool
    chunks: list[RetrievedChunk] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    model_version: str = ""


def answer_with_rag(
    session: Session,
    question: str,
    *,
    subject: str = "",
    chapter: str = "",
    top_k: int = 5,
    min_score: float = 0.18,
    embedding_provider: EmbeddingProvider | None = None,
    router: ModelRouter | None = None,
    cfg: AppConfig | None = None,
    strict_grounding: bool = True,
) -> RagAnswerResult:
    """Retrieve grounded chunks, build context, generate cited answer, or report insufficient context."""
    active_cfg = cfg or AppConfig.from_env()
    raw_hits = hybrid_retrieve(
        session,
        question,
        subject=subject,
        chapter=chapter,
        top_k=max(top_k * 2, 6),
        min_score=min_score,
        embedding_provider=embedding_provider,
    )
    ranked = rerank_candidates(question, raw_hits, subject_hint=subject, chapter_hint=chapter, top_k=top_k)

    if not ranked:
        if strict_grounding:
            return RagAnswerResult(answer=format_insufficient_context_reply(question), grounded=False)
        active_router = router or ModelRouter(active_cfg)
        res = active_router.generate(question)
        return RagAnswerResult(answer=res.text, grounded=False, model_version=res.model_version)

    context = build_grounded_context(ranked)
    citations = build_citations(ranked)
    prompt_spec = get_prompt_template("rag_grounded_answer", cfg=active_cfg)
    prompt = prompt_spec.template.format(context=context, question=question)

    active_router = router or ModelRouter(active_cfg)
    gen = active_router.generate(prompt)
    citation_block = "\n".join(c.format_line() for c in citations)
    final_answer = f"{gen.text}\n\n*Sources:*\n{citation_block}" if citation_block else gen.text
    return RagAnswerResult(
        answer=final_answer,
        grounded=True,
        chunks=ranked,
        citations=citations,
        model_version=gen.model_version,
    )


def evaluate_retrieval_metrics(
    retrieved_ids: Sequence[str],
    relevant_ids: set[str],
    *,
    k: int = 5,
) -> dict[str, float]:
    """Compute Recall@K, Precision@K, and Mean Reciprocal Rank (MRR) for RAG evaluation."""
    top = list(retrieved_ids[:k])
    if not relevant_ids or not top:
        return {"recall_at_k": 0.0, "precision_at_k": 0.0, "mrr": 0.0}
    hits = [rid for rid in top if rid in relevant_ids]
    recall = len(set(hits)) / len(relevant_ids)
    precision = len(hits) / len(top)
    mrr = 0.0
    for idx, rid in enumerate(top, start=1):
        if rid in relevant_ids:
            mrr = 1.0 / idx
            break
    return {
        "recall_at_k": round(recall, 4),
        "precision_at_k": round(precision, 4),
        "mrr": round(mrr, 4),
    }
