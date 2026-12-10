"""Grounded context builder with prompt-injection sanitization."""

from __future__ import annotations

from rag.retriever import RetrievedChunk
from security.sanitizer import sanitize_untrusted_text


def build_grounded_context(chunks: list[RetrievedChunk], *, max_chars: int = 6000) -> str:
    """Format retrieved chunks into delimited, sanitized context blocks for generation."""
    if not chunks:
        return ""
    blocks: list[str] = []
    total = 0
    for idx, ch in enumerate(chunks, start=1):
        page_str = f", p. {ch.page_number}" if ch.page_number else ""
        chap_str = f", Ch: {ch.chapter}" if ch.chapter else ""
        safe_body = sanitize_untrusted_text(ch.content, max_chars=1600)
        entry = f"[Source {idx}: {ch.title} ({ch.source_name}{chap_str}{page_str})]\n{safe_body}"
        if total + len(entry) > max_chars and blocks:
            break
        blocks.append(entry)
        total += len(entry) + 2
    return "\n\n".join(blocks)
