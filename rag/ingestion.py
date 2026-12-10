"""Multi-format incremental RAG ingestion pipeline and CLI (python -m rag.ingestion)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import logging
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from config import AppConfig
from database.models import KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from database.session import get_db_session, init_database
from image_research.chapter_detector import detect_subject_and_chapter
from rag.chunker import chunk_parsed_sections
from rag.document_parser import parse_document_file
from rag.embeddings import EmbeddingProvider, get_embedding_provider
from rag.vector_store import ensure_embedding_metadata

logger = logging.getLogger("study_coach_bot.rag_ingestion")

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown", ".csv", ".html", ".htm"}


@dataclass(frozen=True)
class IngestionStats:
    files_scanned: int
    documents_ingested: int
    documents_skipped_duplicate: int
    chunks_created: int


def _get_or_create_source(
    session: Session,
    *,
    name: str,
    source_type: str,
    licence: str,
    url: str = "",
    academic_year: str = "2026-27",
) -> KnowledgeSource:
    src = session.scalar(select(KnowledgeSource).where(KnowledgeSource.name == name))
    if src is not None:
        return src
    src = KnowledgeSource(
        name=name[:256],
        source_type=source_type[:64],
        licence=licence[:128],
        url=url[:1024] or None,
        academic_year=academic_year[:32],
        is_verified=True,
    )
    session.add(src)
    session.flush()
    return src


def ingest_file(
    session: Session,
    file_path: Path | str,
    *,
    source_name: str = "NCERT / CBSE Class 10 Official Pack",
    source_type: str = "ncert",
    licence: str = "Official Educational / Open",
    source_url: str = "",
    subject: str = "",
    chapter: str = "",
    class_level: str = "Class 10",
    academic_year: str = "2026-27",
    embedding_provider: EmbeddingProvider | None = None,
) -> tuple[bool, int]:
    """Ingest a single document incrementally with SHA-256 deduplication. Returns (ingested, chunk_count)."""
    path = Path(file_path)
    if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return False, 0

    raw_bytes = path.read_bytes()
    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    existing = session.scalar(select(KnowledgeDocument).where(KnowledgeDocument.file_hash == file_hash))
    if existing is not None:
        return False, 0

    sections = parse_document_file(path)
    if not sections:
        return False, 0

    preview = sections[0].content[:600]
    detected = detect_subject_and_chapter(path.stem.replace("_", " "), content_preview=preview)
    eff_subject = subject or detected.subject or "CBSE Class 10"
    eff_chapter = chapter or detected.chapter or path.stem.replace("_", " ").title()

    src = _get_or_create_source(
        session,
        name=source_name,
        source_type=source_type,
        licence=licence,
        url=source_url,
        academic_year=academic_year,
    )

    page_nums = [s.page_number for s in sections if s.page_number]
    page_count = max(page_nums) if page_nums else 1
    doc = KnowledgeDocument(
        source_id=src.id,
        title=path.stem.replace("_", " ").title()[:256],
        subject=eff_subject[:64],
        class_level=class_level[:32],
        chapter=eff_chapter[:128],
        file_path=str(path)[:512],
        file_hash=file_hash,
        page_count=page_count,
        meta={"academic_year": academic_year, "extension": path.suffix.lower()},
    )
    session.add(doc)
    session.flush()

    chunks = chunk_parsed_sections(sections)
    provider = embedding_provider or get_embedding_provider()
    ensure_embedding_metadata(
        session,
        provider=provider.provider_name,
        model_name=provider.model_name,
        dimensions=provider.dimensions,
    )
    vectors = provider.embed_batch([c.content for c in chunks])
    dialect = session.bind.dialect.name if session.bind is not None else "sqlite"

    for ch, vec in zip(chunks, vectors):
        row = KnowledgeChunk(
            document_id=doc.id,
            chunk_index=ch.chunk_index,
            heading=ch.heading,
            topic=ch.topic,
            page_number=ch.page_number,
            content=ch.content,
            embedding=vec,
            token_count=ch.token_count,
            meta={"subject": eff_subject, "chapter": eff_chapter, **ch.metadata},
        )
        session.add(row)
        session.flush()
        if dialect == "postgresql":
            session.execute(
                text("UPDATE knowledge_chunks SET search_tsv = to_tsvector('english', :txt) WHERE id = :cid"),
                {"txt": ch.content, "cid": row.id},
            )

    return True, len(chunks)


def ingest_directory(
    session: Session,
    directory: Path | str,
    *,
    source_name: str = "NCERT / CBSE Class 10 Official Pack",
    source_type: str = "ncert",
    licence: str = "Official Educational / Open",
    subject: str = "",
    chapter: str = "",
    embedding_provider: EmbeddingProvider | None = None,
) -> IngestionStats:
    root = Path(directory)
    if not root.exists():
        raise FileNotFoundError(f"Ingestion path does not exist: {root}")

    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
    scanned = 0
    ingested = 0
    skipped = 0
    total_chunks = 0

    for fp in files:
        scanned += 1
        inferred_subj = subject
        if not inferred_subj and fp.parent != root:
            parent_name = fp.parent.name.lower().replace("_", " ")
            subj_map = {
                "mathematics": "Mathematics",
                "maths": "Mathematics",
                "science": "Science",
                "social science": "Social Science",
                "sst": "Social Science",
                "english": "English",
                "hindi": "Hindi",
            }
            inferred_subj = subj_map.get(parent_name, "")

        did_ingest, n_chunks = ingest_file(
            session,
            fp,
            source_name=source_name,
            source_type=source_type,
            licence=licence,
            subject=inferred_subj,
            chapter=chapter,
            embedding_provider=embedding_provider,
        )
        if did_ingest:
            ingested += 1
            total_chunks += n_chunks
        else:
            skipped += 1

    return IngestionStats(
        files_scanned=scanned,
        documents_ingested=ingested,
        documents_skipped_duplicate=skipped,
        chunks_created=total_chunks,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest CBSE Class 10 educational documents into RAG vector store.")
    parser.add_argument("--path", required=True, help="File or directory path to ingest")
    parser.add_argument("--source-name", default="NCERT / CBSE Class 10 Official Pack")
    parser.add_argument("--source-type", default="ncert")
    parser.add_argument("--licence", default="Official Educational / Open")
    parser.add_argument("--subject", default="")
    parser.add_argument("--chapter", default="")
    parser.add_argument("--offline", action="store_true", help="Use deterministic offline embeddings")
    args = parser.parse_args()

    cfg = AppConfig.from_env()
    if not cfg.database_configured:
        raise SystemExit("DATABASE_URL is not configured. Set DATABASE_URL before running ingestion.")
    init_database(cfg.database_url)
    provider = get_embedding_provider(cfg, prefer_offline=args.offline)
    with get_db_session(cfg.database_url) as session:
        stats = ingest_directory(
            session,
            Path(args.path),
            source_name=args.source_name,
            source_type=args.source_type,
            licence=args.licence,
            subject=args.subject,
            chapter=args.chapter,
            embedding_provider=provider,
        )
    print(
        f"Ingestion complete: scanned={stats.files_scanned}, "
        f"ingested={stats.documents_ingested}, skipped_duplicates={stats.documents_skipped_duplicate}, "
        f"chunks={stats.chunks_created}"
    )


if __name__ == "__main__":
    main()
