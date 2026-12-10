"""Image validation, content hashing, duplicate detection, and Pillow label overlay helpers."""

from __future__ import annotations

import hashlib
import io
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont

from image_research.image_validation import (
    has_watermark_or_ad_signals,
    validate_image_bytes,
)


def compute_image_sha256(image_bytes: bytes) -> str:
    """Compute SHA-256 content hash for image deduplication."""
    return hashlib.sha256(image_bytes or b"").hexdigest()


def overlay_diagram_labels(
    image_bytes: bytes,
    *,
    title: str,
    labels: Sequence[str],
) -> bytes:
    """Render clean, verified educational labels in a crisp bottom legend strip on raster diagrams."""
    clean_labels = [str(lbl).strip() for lbl in labels if str(lbl).strip()][:8]
    if not image_bytes or not clean_labels:
        return image_bytes

    try:
        with Image.open(io.BytesIO(image_bytes)) as src:
            rgb = src.convert("RGB")
            w, h = rgb.size
            strip_h = 56 if len(clean_labels) <= 4 else 82
            canvas = Image.new("RGB", (w, h + strip_h), (248, 250, 252))
            canvas.paste(rgb, (0, 0))
            draw = ImageDraw.Draw(canvas)
            draw.line([(0, h), (w, h)], fill=(203, 213, 225), width=2)
            font = ImageFont.load_default()
            header = f"{title} — Key Labels:" if title else "Key Labels:"
            draw.text((14, h + 8), header, fill=(20, 43, 79), font=font)
            label_line_1 = " • ".join(clean_labels[:4])
            draw.text((14, h + 28), label_line_1, fill=(30, 41, 59), font=font)
            if len(clean_labels) > 4:
                label_line_2 = " • ".join(clean_labels[4:8])
                draw.text((14, h + 48), label_line_2, fill=(30, 41, 59), font=font)
            out = io.BytesIO()
            canvas.save(out, format="PNG", optimize=True)
            return out.getvalue()
    except Exception:
        return image_bytes


__all__ = [
    "compute_image_sha256",
    "has_watermark_or_ad_signals",
    "overlay_diagram_labels",
    "validate_image_bytes",
]
