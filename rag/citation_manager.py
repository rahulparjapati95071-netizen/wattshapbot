"""Citation formatting and honest ungrounded fallback messages."""

from __future__ import annotations

from dataclasses import dataclass

from rag.retriever import RetrievedChunk


@dataclass(frozen=True)
class Citation:
    index: int
    title: str
    source_name: str
    chapter: str
    page_number: int | None
    source_url: str

    def format_line(self) -> str:
        parts = [f"[{self.index}] {self.title}", self.source_name]
        if self.chapter:
            parts.append(f"Chapter: {self.chapter}")
        if self.page_number:
            parts.append(f"p. {self.page_number}")
        if self.source_url:
            parts.append(self.source_url)
        return " — ".join(p for p in parts if p)


def build_citations(chunks: list[RetrievedChunk]) -> list[Citation]:
    seen: set[tuple[str, str, int | None]] = set()
    citations: list[Citation] = []
    for ch in chunks:
        key = (ch.document_id, ch.chapter, ch.page_number)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            Citation(
                index=len(citations) + 1,
                title=ch.title,
                source_name=ch.source_name,
                chapter=ch.chapter,
                page_number=ch.page_number,
                source_url=ch.source_url,
            )
        )
    return citations


def format_insufficient_context_reply(query: str) -> str:
    return (
        f"The verified NCERT/CBSE source material currently in the knowledge base does not establish "
        f"a complete grounded answer for: '{query}'. Please ingest the relevant NCERT chapter or "
        "ask a specific syllabus question."
    )
