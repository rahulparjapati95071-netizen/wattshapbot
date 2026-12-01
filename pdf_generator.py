"""Public PDF generation entrypoint preserving backward-compatible API."""

from __future__ import annotations

from pdf_engine.core.generator import (
    build_study_pdf,
    make_pdf_filename,
    render_study_document_pdf,
)
from pdf_engine.core.pdf_validator import PDFValidationError, validate_pdf_bytes

__all__ = [
    "PDFValidationError",
    "build_study_pdf",
    "make_pdf_filename",
    "render_study_document_pdf",
    "validate_pdf_bytes",
]
