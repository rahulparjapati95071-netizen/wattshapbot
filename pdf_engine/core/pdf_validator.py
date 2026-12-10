"""Automated structural & layout validator run on every generated PDF before delivery."""

from __future__ import annotations

from dataclasses import dataclass, field
import io
from typing import Any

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
