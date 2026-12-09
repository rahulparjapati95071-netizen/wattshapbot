"""Core PDF Generator orchestrating Cover Page, Dynamic TOC, Subject Templates, and Validation."""

from __future__ import annotations

import logging
import re

from pdf_engine.core.academic_validator import apply_ncert_verified_corrections, audit_study_document
from pdf_engine.core.layout_manager import render_block
from pdf_engine.core.page_manager import (
    AcademicPDF,
    draw_cover_page,
    estimate_toc_pages,
    render_toc_page,
)
from pdf_engine.core.pdf_validator import PDFValidationError, validate_pdf_bytes
from pdf_engine.templates import get_subject_template
from pdf_templates import ParagraphBlock, StudyDocument, clean_inline_prose, parse_study_document

logger = logging.getLogger("study_coach_bot.pdf")


def make_pdf_filename(topic: str, doc_type: str = "", subject: str = "") -> str:
    """Build a safe downloadable PDF filename from a topic string."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (topic or "Study_Notes")).strip("_")
    slug = re.sub(r"^(?:CBSE_Class_?10_)+", "", slug, flags=re.IGNORECASE)
    slug = slug[:44].strip("_")
    if not slug or slug.isdigit():
        subj_slug = re.sub(r"[^a-zA-Z0-9]+", "_", subject or "Study").strip("_")
        type_slug = re.sub(r"[^a-zA-Z0-9]+", "_", doc_type or "Notes").strip("_")
        slug = f"{subj_slug}_{type_slug}".strip("_") or "Study_Notes"
    return f"CBSE_Class10_{slug}.pdf"


def render_study_document_pdf(
    doc: StudyDocument,
    *,
    validate: bool = True,
    enrich_visuals: bool = False,
    enable_web_search: bool = True,
) -> tuple[bytes, str]:
    """Render a StudyDocument into a validated A4 PDF with Cover Page, Dynamic TOC, and Subject Template."""
    clean_doc, ncert_fixes = apply_ncert_verified_corrections(doc)
    if ncert_fixes:
        logger.info("Applied NCERT verified corrections (%s): %s", doc.title, ncert_fixes)

    if enrich_visuals:
        try:
            from image_research.pipeline import enrich_study_document_with_visuals

            clean_doc, _assets = enrich_study_document_with_visuals(
                clean_doc,
                topic=clean_doc.title,
                enable_web_search=enable_web_search,
            )
        except Exception as exc:
            logger.warning("Visual enrichment skipped safely (%s): %s", clean_doc.title, exc)

    template = get_subject_template(clean_doc.subject)
    prepared_doc = template.prepare_document(clean_doc)

    academic_report = audit_study_document(prepared_doc)
    if academic_report.issues:
        logger.debug(
            "Academic audit findings (%s): %s",
            prepared_doc.title,
            [i.finding for i in academic_report.issues],
        )

    # Guarantee at least one content section if input had only overview/prose
    if not prepared_doc.sections:
        fallback_txt = prepared_doc.overview or f"CBSE Class 10 study notes on {prepared_doc.title}."
        prepared_doc.sections.append(
            type(prepared_doc.sections[0]) if prepared_doc.sections else __import__("pdf_templates").StudySection(
                heading="Key Concepts",
                blocks=[ParagraphBlock(fallback_txt)],
            )
        )

    pdf = AcademicPDF(
        prepared_doc,
        accent_color=template.accent_color,
        subject_badge_label=template.badge_label,
    )
    pdf.alias_nb_pages()

    # Page 1: Cover Page (no running header/footer)
    pdf.add_page()
    draw_cover_page(pdf, prepared_doc, template.accent_color)

    # Page 2: Dynamic Table of Contents placeholder (expands automatically if >1 page)
    pdf.add_page()
    pdf.insert_toc_placeholder(
        render_toc_page,
        pages=1,
        allow_extra_pages=True,
        reset_page_indices=False,
    )

    # Page 3+: Main Content + Final Revision/Summary Sections
    for idx, section in enumerate(prepared_doc.sections, start=1):
        template.render_section(pdf, idx, section)

    raw_output = pdf.output()
    pdf_bytes = bytes(raw_output) if isinstance(raw_output, (bytearray, bytes)) else bytes(raw_output)

    if validate:
        report = validate_pdf_bytes(pdf_bytes)
        if not report.ok:
            raise PDFValidationError("; ".join(report.errors))
        if report.warnings:
            logger.debug("PDF validation warnings (%s): %s", prepared_doc.title, report.warnings[:5])

    return pdf_bytes, make_pdf_filename(prepared_doc.title, prepared_doc.document_type, prepared_doc.subject)


def build_study_pdf(
    topic: str,
    body_text: str,
    *,
    validate: bool = True,
    enrich_visuals: bool = False,
    enable_web_search: bool = True,
) -> tuple[bytes, str]:
    """Parse structured JSON or Markdown content and render a validated A4 study PDF."""
    doc = parse_study_document(clean_inline_prose(topic) or "Study Notes", body_text)
    return render_study_document_pdf(
        doc,
        validate=validate,
        enrich_visuals=enrich_visuals,
        enable_web_search=enable_web_search,
    )
