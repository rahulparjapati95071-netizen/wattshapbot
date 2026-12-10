"""Semantic embeddings bridge for ML classifiers, clustering, and image-text matching."""

from rag.embeddings import DeterministicHashEmbeddingProvider, EmbeddingProvider, GeminiEmbeddingProvider, get_embedding_provider
from rag.vector_store import cosine_similarity

__all__ = [
    "DeterministicHashEmbeddingProvider",
    "EmbeddingProvider",
    "GeminiEmbeddingProvider",
    "cosine_similarity",
    "get_embedding_provider",
]
