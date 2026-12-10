"""Retrieval-Augmented Generation (RAG) engine grounded in PostgreSQL + pgvector."""

from __future__ import annotations

from rag.chunker import TextChunk, chunk_parsed_sections
from rag.citation_manager import Citation, build_citations, format_insufficient_context_reply
from rag.context_builder import build_grounded_context
from rag.document_parser import ParsedSection, parse_document_file
from rag.embeddings import EmbeddingProvider, GeminiEmbeddingProvider, get_embedding_provider
from rag.rag_pipeline import RagAnswerResult, answer_with_rag, evaluate_retrieval_metrics
from rag.reranker import rerank_candidates
from rag.retriever import RetrievedChunk, hybrid_retrieve

__all__ = [
    "Citation",
    "EmbeddingProvider",
    "GeminiEmbeddingProvider",
    "ParsedSection",
    "RagAnswerResult",
    "RetrievedChunk",
    "TextChunk",
    "answer_with_rag",
    "build_citations",
    "build_grounded_context",
    "chunk_parsed_sections",
    "evaluate_retrieval_metrics",
    "format_insufficient_context_reply",
    "get_embedding_provider",
    "hybrid_retrieve",
    "ingest_directory",
    "ingest_file",
    "parse_document_file",
    "rerank_candidates",
]


def __getattr__(name: str):
    if name in {"ingest_directory", "ingest_file"}:
        from rag import ingestion

        return getattr(ingestion, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
