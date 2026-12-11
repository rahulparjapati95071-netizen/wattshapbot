"""PDF quality validation facade with PyMuPDF bounding-box checks and JSON reporting."""

from pdf_engine.core.pdf_validator import (
    PDFValidationError,
    PDFValidationResult,
    validate_chapter_pdf_quality,
    validate_pdf_bytes,
)

__all__ = [
    "PDFValidationError",
    "PDFValidationResult",
    "validate_chapter_pdf_quality",
    "validate_pdf_bytes",
]
