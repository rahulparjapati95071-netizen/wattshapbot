"""Local Markdown Knowledge Base retriever for offline/fallback RAG grounding."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

_KB_ROOT = Path(__file__).resolve().parent.parent / "knowledge_base"


@dataclass(frozen=True)
class LocalKBChunk:
    title: str
    subject: str
    chapter: str
    heading: str
    content: str
    source_path: str
    score: float


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-zA-Z0-9\u0900-\u097f]{2,}", (text or "").lower())
        if tok not in {"class", "cbse", "notes", "chapter", "the", "and", "for", "with", "from", "into"}
    }


def _split_markdown_sections(path: Path) -> list[tuple[str, str, str]]:
    """Return list of (doc_title, heading, content) chunks from a knowledge base Markdown file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    doc_title = path.stem.replace("_", " ").title()
    sections: list[tuple[str, str, str]] = []
    current_h = doc_title
    buf: list[str] = []

    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            doc_title = s[2:].strip()
            continue
        if s.startswith("## "):
            if buf:
                sections.append((doc_title, current_h, "\n".join(buf).strip()))
                buf = []
            current_h = s[3:].strip()
            continue
        if s.startswith("### "):
            if buf:
                sections.append((doc_title, current_h, "\n".join(buf).strip()))
                buf = []
            current_h = s[4:].strip()
            continue
        if s:
            buf.append(line)

    if buf:
        sections.append((doc_title, current_h, "\n".join(buf).strip()))
    return sections


def retrieve_local_kb_chunks(
    query: str,
    *,
    subject: str = "",
    chapter: str = "",
    top_k: int = 5,
    kb_root: Path | None = None,
) -> list[LocalKBChunk]:
    """Search local Markdown knowledge_base files when DB RAG is empty or unconfigured."""
    root = kb_root or _KB_ROOT
    if not root.is_dir():
        return []

    q_tokens = _tokenize(f"{query} {chapter} {subject}")
    chap_tokens = _tokenize(chapter)
    subj_low = (subject or "").strip().lower()

    scored: list[LocalKBChunk] = []
    for md_path in sorted(root.rglob("*.md")):
        rel_low = str(md_path.relative_to(root)).lower()
        subj_boost = 0.0
        if subj_low:
            norm_subj = subj_low.replace(" ", "_")
            if norm_subj in rel_low or subj_low in rel_low:
                subj_boost = 0.25

        for doc_title, heading, body in _split_markdown_sections(md_path):
            if not body:
                continue
            hay_tokens = _tokenize(f"{doc_title} {heading} {body}")
            if not hay_tokens:
                continue
            overlap = len(q_tokens & hay_tokens)
            chap_overlap = len(chap_tokens & hay_tokens) if chap_tokens else 0
            if overlap == 0 and chap_overlap == 0:
                continue
            score = (
                (overlap / max(1, min(len(q_tokens), 8))) * 0.65
                + (chap_overlap / max(1, len(chap_tokens))) * 0.35
                + subj_boost
            )
            scored.append(
                LocalKBChunk(
                    title=doc_title,
                    subject=subject or doc_title,
                    chapter=chapter or heading,
                    heading=heading,
                    content=body[:1800],
                    source_path=str(md_path),
                    score=round(score, 4),
                )
            )

    scored.sort(key=lambda c: c.score, reverse=True)
    return scored[:top_k]


def build_local_kb_context(
    query: str,
    *,
    subject: str = "",
    chapter: str = "",
    top_k: int = 5,
) -> str:
    """Format top local NCERT Markdown chunks into grounded RAG context."""
    chunks = retrieve_local_kb_chunks(query, subject=subject, chapter=chapter, top_k=top_k)
    if not chunks:
        return ""
    blocks = []
    for idx, ch in enumerate(chunks, start=1):
        blocks.append(f"[NCERT KB {idx} | {ch.title} — {ch.heading}]\n{ch.content}")
    return "\n\n".join(blocks)
