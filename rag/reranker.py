"""Candidate reranker combining hybrid similarity, exact term coverage, and metadata match."""

from __future__ import annotations

from dataclasses import replace
import re

from rag.retriever import RetrievedChunk


def rerank_candidates(
    query: str,
    candidates: list[RetrievedChunk],
    *,
    subject_hint: str = "",
    chapter_hint: str = "",
    top_k: int = 5,
) -> list[RetrievedChunk]:
    if not candidates:
        return []

    q_terms = {t.lower() for t in re.findall(r"[a-zA-Z0-9\u0900-\u097f]{3,}", query or "")}
    reranked: list[RetrievedChunk] = []
    for cand in candidates:
        hay = f"{cand.heading} {cand.topic} {cand.content}".lower()
        term_cov = (sum(1 for t in q_terms if t in hay) / max(1, len(q_terms))) if q_terms else 0.0
        subj_boost = 0.1 if subject_hint and cand.subject.lower() == subject_hint.lower() else 0.0
        chap_boost = 0.12 if chapter_hint and chapter_hint.lower() in cand.chapter.lower() else 0.0
        official_boost = 0.05 if cand.source_type in {"ncert", "cbse_syllabus", "cbse_sample_paper"} else 0.0
        score = min(1.0, 0.65 * cand.hybrid_score + 0.25 * term_cov + subj_boost + chap_boost + official_boost)
        reranked.append(replace(cand, hybrid_score=round(score, 4)))

    reranked.sort(key=lambda r: r.hybrid_score, reverse=True)
    return reranked[:top_k]
