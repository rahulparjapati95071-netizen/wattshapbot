"""Automated structural & layout validator run on every generated PDF before delivery."""

from __future__ import annotations

from dataclasses import dataclass, field
import io
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ai_engine.schemas import ChapterCoverageReport
    from pdf_templates import StudyDocument

# A4 in PDF points (72 pt/in): 595.28 x 841.89
A4_WIDTH_PT = 595.28
A4_HEIGHT_PT = 841.89
PT_TO_MM = 25.4 / 72.0


class PDFValidationError(RuntimeError):
    """Raised when a generated PDF fails critical quality or structural checks."""


@dataclass(frozen=True)
class PDFValidationResult:
    """Detailed validation report for a generated PDF."""

    ok: bool
    page_count: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "page_count": self.page_count,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "details": dict(self.details),
        }


def validate_pdf_bytes(pdf_bytes: bytes, *, strict_margins: bool = True) -> PDFValidationResult:
    """Validate PDF structure, A4 size, embedded fonts, blank pages, and margin bounds."""
    errors: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {"size_bytes": len(pdf_bytes or b"")}

    if not pdf_bytes or len(pdf_bytes) < 1000:
        errors.append("Generated PDF is empty or unexpectedly small.")
        return PDFValidationResult(False, 0, errors, warnings, details)

    if not pdf_bytes.startswith(b"%PDF-") or b"%%EOF" not in pdf_bytes[-1024:]:
        errors.append("Invalid PDF header or missing %%EOF trailer.")
        return PDFValidationResult(False, 0, errors, warnings, details)

    try:
        import pymupdf  # type: ignore[import-untyped]
        return _validate_with_pymupdf(pdf_bytes, pymupdf, strict_margins=strict_margins)
    except ImportError:
        pass

    try:
        from pypdf import PdfReader  # type: ignore[import-untyped]
        return _validate_with_pypdf(pdf_bytes, PdfReader)
    except ImportError:
        details["validator"] = "basic_signature"
        return PDFValidationResult(True, 1, errors, warnings, details)


def _validate_with_pymupdf(
    pdf_bytes: bytes,
    pymupdf_mod: Any,
    *,
    strict_margins: bool,
) -> PDFValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    fonts_seen: set[str] = set()
    page_count = 0

    try:
        doc = pymupdf_mod.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        return PDFValidationResult(False, 0, [f"PyMuPDF failed to open PDF: {exc}"])

    try:
        page_count = len(doc)
        if page_count == 0:
            errors.append("PDF has 0 pages.")
            return PDFValidationResult(False, 0, errors)

        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            if abs(rect.width - A4_WIDTH_PT) > 3.0 or abs(rect.height - A4_HEIGHT_PT) > 3.0:
                errors.append(
                    f"Page {idx} is not A4 ({rect.width:.1f}x{rect.height:.1f} pt)."
                )

            text = page.get_text("text") or ""
            if "\ufffd" in text:
                errors.append(f"Page {idx} contains U+FFFD replacement glyph(s).")

            drawings = page.get_drawings()
            images = page.get_images()
            if not text.strip() and not drawings and not images:
                errors.append(f"Page {idx} is completely blank.")

            for f in page.get_fonts():
                fonts_seen.add(str(f[3]))

            if strict_margins and idx >= 2:
                # Check embedded raster image bounding boxes never overlap header/footer or page edges
                for img_info in page.get_image_info(xrefs=True) or []:
                    ix0, iy0, ix1, iy1 = img_info.get("bbox", (0, 0, 0, 0))
                    if ix1 > ix0 and iy1 > iy0:
                        ix0_mm = ix0 * PT_TO_MM
                        iy0_mm = iy0 * PT_TO_MM
                        ix1_mm = ix1 * PT_TO_MM
                        iy1_mm = iy1 * PT_TO_MM
                        if iy0_mm < 15.0 or iy1_mm > 282.0:
                            errors.append(
                                f"Page {idx} embedded image overlaps header/footer ({iy0_mm:.1f}..{iy1_mm:.1f} mm)."
                            )
                        if ix0_mm < 12.0 or ix1_mm > 198.0:
                            errors.append(
                                f"Page {idx} embedded image clipped horizontally ({ix0_mm:.1f}..{ix1_mm:.1f} mm)."
                            )

                # Check text span bounding boxes inside main body area (20mm..277mm vertical)
                blocks = (page.get_text("dict") or {}).get("blocks") or []
                for blk in blocks:
                    if blk.get("type") != 0:
                        continue
                    x0, y0, x1, y1 = blk.get("bbox", (0, 0, 0, 0))
                    y0_mm = y0 * PT_TO_MM
                    y1_mm = y1 * PT_TO_MM
                    x0_mm = x0 * PT_TO_MM
                    x1_mm = x1 * PT_TO_MM
                    # Ignore running header (<17mm) and running footer (>280mm)
                    if y0_mm >= 17.0 and y1_mm <= 280.0:
                        if x0_mm < 17.5 or x1_mm > 192.5:
                            warnings.append(
                                f"Page {idx} body block approaches horizontal margin ({x0_mm:.1f}..{x1_mm:.1f} mm)."
                            )

        if not fonts_seen:
            errors.append("No embedded fonts detected in PDF.")

        return PDFValidationResult(
            ok=len(errors) == 0,
            page_count=page_count,
            errors=errors,
            warnings=warnings,
            details={
                "validator": "pymupdf",
                "size_bytes": len(pdf_bytes),
                "fonts": sorted(fonts_seen),
            },
        )
    finally:
        doc.close()


def _validate_with_pypdf(pdf_bytes: bytes, pdf_reader_cls: Any) -> PDFValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        reader = pdf_reader_cls(io.BytesIO(pdf_bytes))
        page_count = len(reader.pages)
        if page_count == 0:
            errors.append("PDF has 0 pages.")
        for idx, page in enumerate(reader.pages, start=1):
            box = page.mediabox
            w = float(box.width)
            h = float(box.height)
            if abs(w - A4_WIDTH_PT) > 3.0 or abs(h - A4_HEIGHT_PT) > 3.0:
                errors.append(f"Page {idx} is not A4 ({w:.1f}x{h:.1f} pt).")
            txt = (page.extract_text() or "").strip()
            if not txt and idx >= 2:
                warnings.append(f"Page {idx} has minimal extracted text.")
        return PDFValidationResult(
            ok=len(errors) == 0,
            page_count=page_count,
            errors=errors,
            warnings=warnings,
            details={"validator": "pypdf", "size_bytes": len(pdf_bytes)},
        )
    except Exception as exc:
        return PDFValidationResult(False, 0, [f"pypdf failed to parse PDF: {exc}"])


_FABRICATED_PYQ_RE = re.compile(
    r"\bCBSE\s+(?:Board\s+)?(?:Sample\s+Paper\s+)?20(?:1\d|2[0-6])\b",
    re.IGNORECASE,
)


def validate_chapter_pdf_quality(
    pdf_bytes: bytes,
    *,
    doc: StudyDocument | None = None,
    coverage_report: ChapterCoverageReport | None = None,
    require_images: bool = False,
    expect_hindi: bool = False,
    strict_coverage: bool = False,
    strict_margins: bool = True,
) -> PDFValidationResult:
    """Strict quality gate inspecting rendered pages, embedded images, Hindi fonts, links, and coverage."""
    base = validate_pdf_bytes(pdf_bytes, strict_margins=strict_margins)
    errors = list(base.errors)
    warnings = list(base.warnings)
    details = dict(base.details)

    if not base.ok and base.page_count == 0:
        details["quality_score"] = 0.0
        return PDFValidationResult(False, 0, errors, warnings, details)

    embedded_raster_count = 0
    broken_images = 0
    vector_drawings = 0
    toc_links = 0
    devanagari_chars = 0
    seen_paragraphs: dict[str, int] = {}
    duplicate_paragraphs: list[str] = []
    full_text_parts: list[str] = []
    fonts_seen = set(details.get("fonts") or [])

    try:
        import pymupdf  # type: ignore[import-untyped]

        pdf_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        try:
            for idx, page in enumerate(pdf_doc, start=1):
                txt = page.get_text("text") or ""
                full_text_parts.append(txt)
                devanagari_chars += len(re.findall(r"[\u0900-\u097f]", txt))

                if idx == 2:
                    toc_links = len(page.get_links() or [])

                imgs = page.get_images(full=True) or []
                embedded_raster_count += len(imgs)
                for img_info in page.get_image_info(xrefs=True) or []:
                    w = int(img_info.get("width") or 0)
                    h = int(img_info.get("height") or 0)
                    bx0, by0, bx1, by1 = img_info.get("bbox", (0, 0, 0, 0))
                    if w <= 0 or h <= 0 or bx1 <= bx0 or by1 <= by0:
                        broken_images += 1

                if idx >= 3:
                    vector_drawings += len(page.get_drawings() or [])
                    for para in re.split(r"\n\s*\n", txt):
                        norm = " ".join(para.split())
                        if len(norm) >= 110 and not norm.startswith("CBSE Class 10"):
                            seen_paragraphs[norm] = seen_paragraphs.get(norm, 0) + 1
                            if seen_paragraphs[norm] == 2:
                                duplicate_paragraphs.append(norm[:90])

                for f in page.get_fonts():
                    fonts_seen.add(str(f[3]))
        finally:
            pdf_doc.close()
    except ImportError:
        pass

    full_text = "\n".join(full_text_parts)
    figure_mentions = len(re.findall(r"\bFigure\s+\d+\.", full_text))

    if broken_images > 0:
        errors.append(f"Detected {broken_images} broken or zero-sized embedded image(s).")

    if require_images and embedded_raster_count == 0 and figure_mentions == 0:
        errors.append("No embedded educational images or labelled figures found in final PDF.")

    if doc is not None:
        from pdf_templates import DiagramBlock

        web_diags = [
            blk
            for sec in doc.sections
            for blk in sec.blocks
            if isinstance(blk, DiagramBlock) and blk.origin_type == "web_verified"
        ]
        if web_diags and "image sources" not in full_text.lower():
            errors.append("External web images are missing the 'Image Sources and References' attribution table.")

    if duplicate_paragraphs:
        warnings.append(f"Detected {len(duplicate_paragraphs)} repeated paragraph(s) across sections.")

    if expect_hindi:
        if devanagari_chars < 20:
            errors.append("Expected Hindi (Devanagari) content is missing or unreadable in rendered PDF.")
        if not any("deva" in f.lower() or "noto" in f.lower() for f in fonts_seen):
            errors.append("Hindi Devanagari font is not embedded in the rendered PDF.")

    for line in full_text.splitlines():
        if _FABRICATED_PYQ_RE.search(line) and "verified cbse pyq" not in line.lower() and "session" not in line.lower():
            warnings.append(f"Potential unverified PYQ year reference: {line.strip()[:80]}")
            break

    if coverage_report is not None:
        details["coverage_score"] = coverage_report.coverage_score
        details["missing_subtopics"] = list(coverage_report.missing_subtopics)
        details["weak_sections"] = list(coverage_report.weak_sections)
        if strict_coverage and not coverage_report.is_complete:
            for rec in coverage_report.recommendations:
                errors.append(f"Coverage gap: {rec}")
        elif not coverage_report.is_complete:
            for rec in coverage_report.recommendations:
                warnings.append(f"Coverage note: {rec}")

    score = 1.0
    score -= min(0.6, len(errors) * 0.25)
    score -= min(0.25, len(warnings) * 0.05)
    if coverage_report is not None:
        score = round(0.55 * max(0.0, score) + 0.45 * coverage_report.coverage_score, 3)
    else:
        score = round(max(0.0, score), 3)

    details.update(
        {
            "embedded_raster_images": embedded_raster_count,
            "broken_images": broken_images,
            "figure_captions": figure_mentions,
            "vector_drawings": vector_drawings,
            "toc_links": toc_links,
            "devanagari_chars": devanagari_chars,
            "duplicate_paragraphs": duplicate_paragraphs,
            "quality_score": score,
            "fonts": sorted(fonts_seen),
        }
    )

    return PDFValidationResult(
        ok=len(errors) == 0,
        page_count=base.page_count,
        errors=errors,
        warnings=warnings,
        details=details,
    )
