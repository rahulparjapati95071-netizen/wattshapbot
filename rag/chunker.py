"""Heading-aware semantic chunker preserving definitions, formulas, and explanations."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from rag.document_parser import ParsedSection


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    heading: str
    topic: str
    page_number: int | None
    content: str
    token_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def _approx_tokens(text: str) -> int:
    return max(1, len((text or "").split()))


def chunk_parsed_sections(
    sections: list[ParsedSection],
    *,
    max_chars: int = 1100,
    overlap_chars: int = 160,
) -> list[TextChunk]:
    """Split ParsedSections along paragraph boundaries while keeping headings attached."""
    chunks: list[TextChunk] = []
    idx = 0

    for sec in sections:
        heading = (sec.heading or "").strip()
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", sec.content or "") if p.strip()]
        if not paragraphs:
            continue

        current_parts: list[str] = []
        current_len = 0

        def _flush() -> None:
            nonlocal idx, current_parts, current_len
            body = "\n\n".join(current_parts).strip()
            if not body:
                return
            full = f"{heading}\n{body}" if heading and not body.startswith(heading) else body
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    heading=heading[:256],
                    topic=heading[:256],
                    page_number=sec.page_number,
                    content=full,
                    token_count=_approx_tokens(full),
                    metadata=dict(sec.metadata),
                )
            )
            idx += 1
            if overlap_chars > 0 and len(body) > overlap_chars:
                tail = body[-overlap_chars:].strip()
                current_parts = [tail]
                current_len = len(tail)
            else:
                current_parts = []
                current_len = 0

        for para in paragraphs:
            if current_len + len(para) + 2 > max_chars and current_parts:
                _flush()
            current_parts.append(para)
            current_len += len(para) + 2

        if current_parts:
            _flush()

    return chunks
