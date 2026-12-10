"""PDF metadata builder (hashes, attribution summary, model/prompt provenance)."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any

from pdf_templates import DiagramBlock, StudyDocument


@dataclass(frozen=True)
class PDFDocumentMetadata:
    title: str
    subject: str
    document_type: str
    file_hash: str
    page_count: int
    image_count: int
    attribution_count: int
    model_version: str = ""
    prompt_version: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "subject": self.subject,
            "document_type": self.document_type,
            "file_hash": self.file_hash,
            "page_count": self.page_count,
            "image_count": self.image_count,
            "attribution_count": self.attribution_count,
            "model_version": self.model_version,
            "prompt_version": self.prompt_version,
        }


def build_pdf_metadata(
    doc: StudyDocument,
    pdf_bytes: bytes,
    *,
    page_count: int,
    model_version: str = "",
    prompt_version: str = "",
) -> PDFDocumentMetadata:
    diagrams = [b for sec in doc.sections for b in sec.blocks if isinstance(b, DiagramBlock)]
    attributed = [d for d in diagrams if d.origin_type == "web_verified" and (d.source_url or d.source_name)]
    return PDFDocumentMetadata(
        title=doc.title,
        subject=doc.subject,
        document_type=doc.document_type,
        file_hash=hashlib.sha256(pdf_bytes).hexdigest(),
        page_count=page_count,
        image_count=len(diagrams),
        attribution_count=len(attributed),
        model_version=model_version,
        prompt_version=prompt_version,
    )
