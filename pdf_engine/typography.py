"""Typography and Unicode/Devanagari shaping facade over pdf_engine.core."""

from pdf_engine.core.design_system import COLORS, TYPE_SCALE
from pdf_engine.core.font_manager import (
    DEVANAGARI_FONT_FAMILY,
    PRIMARY_FONT_FAMILY,
    configure_academic_fonts,
    sanitize_text_for_pdf,
)

__all__ = [
    "COLORS",
    "DEVANAGARI_FONT_FAMILY",
    "PRIMARY_FONT_FAMILY",
    "TYPE_SCALE",
    "configure_academic_fonts",
    "sanitize_text_for_pdf",
]
