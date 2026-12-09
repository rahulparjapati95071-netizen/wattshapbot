"""Image integrity, format, resolution, blur, safety, and watermark validation."""

from __future__ import annotations

import io
import re

import numpy as np
from PIL import Image

from image_research.types import ImageValidationResult

MIN_RASTER_WIDTH = 360
MIN_RASTER_HEIGHT = 200
MAX_PDF_IMAGE_DIM = 1600
MIN_BLUR_LAPLACIAN_VAR = 18.0
MIN_PIXEL_STD = 8.0

_WATERMARK_AD_BLOCKLIST = re.compile(
    r"\b(?:shutterstock|istockphoto|alamy|gettyimages|dreamstime|123rf|"
    r"depositphotos|vecteezy|watermark(?:ed)?|stock[\s_-]?photo|ad[\s_-]?banner)\b",
    re.IGNORECASE,
)

_SUPPORTED_PIL_FORMATS = {"PNG", "JPEG", "WEBP", "BMP"}


def has_watermark_or_ad_signals(*texts: str) -> bool:
    """Return True if URL, title, or metadata indicates a watermarked or commercial stock preview."""
    combined = " ".join(t for t in texts if t)
    return bool(_WATERMARK_AD_BLOCKLIST.search(combined))


def _measure_blur_and_contrast(img: Image.Image) -> tuple[float, float]:
    """Return (laplacian_edge_variance, grayscale_std_dev) on a normalized preview."""
    gray = img.convert("L")
    gray.thumbnail((512, 512), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.float32)
    std_val = float(arr.std())
    if arr.shape[0] < 3 or arr.shape[1] < 3:
        return 0.0, std_val
    lap = (
        arr[:-2, 1:-1]
        + arr[2:, 1:-1]
        + arr[1:-1, :-2]
        + arr[1:-1, 2:]
        - 4.0 * arr[1:-1, 1:-1]
    )
    return float(lap.var()), std_val


def validate_image_bytes(
    raw_bytes: bytes,
    *,
    mime_hint: str = "",
    url: str = "",
    title: str = "",
    description: str = "",
    min_width: int = MIN_RASTER_WIDTH,
    min_height: int = MIN_RASTER_HEIGHT,
) -> ImageValidationResult:
    """Validate image integrity, format, resolution, sharpness, and watermark safety."""
    reasons: list[str] = []

    if not raw_bytes or len(raw_bytes) < 64:
        return ImageValidationResult(ok=False, reasons=("Image payload is empty or too small.",))

    if has_watermark_or_ad_signals(url, title, description):
        return ImageValidationResult(
            ok=False,
            reasons=("Rejected due to watermark or stock-photo preview signals.",),
        )

    head_text = raw_bytes[:512].decode("utf-8", errors="ignore").lstrip()
    is_svg = (
        "svg" in (mime_hint or "").lower()
        or head_text.startswith("<svg")
        or (head_text.startswith("<?xml") and "<svg" in raw_bytes[:1024].decode("utf-8", errors="ignore"))
    )

    if is_svg:
        svg_text = raw_bytes.decode("utf-8", errors="ignore")
        if "<svg" not in svg_text.lower() or "</svg>" not in svg_text.lower():
            return ImageValidationResult(ok=False, reasons=("Corrupted or incomplete SVG payload.",))
        if re.search(r"<\s*script\b|on(?:load|error|click)\s*=", svg_text, re.IGNORECASE):
            return ImageValidationResult(ok=False, reasons=("Rejected unsafe SVG containing script attributes.",))
        vb = re.search(r'viewBox\s*=\s*"[0-9.\s]+\s+([0-9.]+)\s+([0-9.]+)"', svg_text)
        w, h = (int(float(vb.group(1))), int(float(vb.group(2)))) if vb else (520, 280)
        if w <= 0 or h <= 0:
            w, h = 520, 280
        return ImageValidationResult(
            ok=True,
            width=w,
            height=h,
            mime_type="image/svg+xml",
            file_size=len(raw_bytes),
            is_svg=True,
            blur_score=999.0,
            normalized_bytes=raw_bytes,
        )

    # Raster image validation via Pillow
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            fmt = (probe.format or "").upper()
            probe.verify()
    except Exception as exc:
        return ImageValidationResult(ok=False, reasons=(f"Corrupted or unreadable image file: {exc}",))

    if fmt not in _SUPPORTED_PIL_FORMATS:
        return ImageValidationResult(ok=False, reasons=(f"Unsupported image format: {fmt or 'unknown'}",))

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            w, h = img.size
            if w < min_width or h < min_height:
                reasons.append(f"Resolution too low for A4 print ({w}x{h} px, minimum {min_width}x{min_height}).")

            aspect = (w / h) if h > 0 else 0.0
            if aspect < 0.25 or aspect > 4.5:
                reasons.append(f"Extreme aspect ratio ({aspect:.2f}) unsuitable for PDF layout.")

            blur_var, std_val = _measure_blur_and_contrast(img)
            if std_val < MIN_PIXEL_STD:
                reasons.append("Image appears blank or uniform solid color.")
            elif blur_var < MIN_BLUR_LAPLACIAN_VAR:
                reasons.append(f"Image is excessively blurry (sharpness {blur_var:.1f} < {MIN_BLUR_LAPLACIAN_VAR}).")

            if reasons:
                return ImageValidationResult(
                    ok=False,
                    width=w,
                    height=h,
                    mime_type=f"image/{fmt.lower()}",
                    file_size=len(raw_bytes),
                    blur_score=blur_var,
                    reasons=tuple(reasons),
                )

            # Normalize large or non-RGB images to crisp, compact PNG/JPEG for fpdf2
            work = img
            if max(w, h) > MAX_PDF_IMAGE_DIM:
                work = img.copy()
                work.thumbnail((MAX_PDF_IMAGE_DIM, MAX_PDF_IMAGE_DIM), Image.Resampling.LANCZOS)

            out = io.BytesIO()
            if fmt == "JPEG" and work.mode == "RGB" and max(w, h) <= MAX_PDF_IMAGE_DIM:
                norm_bytes = raw_bytes
                norm_mime = "image/jpeg"
            elif fmt == "JPEG":
                work.convert("RGB").save(out, format="JPEG", quality=88, optimize=True)
                norm_bytes = out.getvalue()
                norm_mime = "image/jpeg"
            else:
                if work.mode not in {"RGB", "RGBA", "L"}:
                    work = work.convert("RGB")
                work.save(out, format="PNG", optimize=True)
                norm_bytes = out.getvalue()
                norm_mime = "image/png"

            nw, nh = work.size
            return ImageValidationResult(
                ok=True,
                width=nw,
                height=nh,
                mime_type=norm_mime,
                file_size=len(norm_bytes),
                is_svg=False,
                blur_score=blur_var,
                normalized_bytes=norm_bytes,
            )
    except Exception as exc:
        return ImageValidationResult(ok=False, reasons=(f"Failed processing image pixels: {exc}",))
