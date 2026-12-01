"""Hindi PDF Template with full Devanagari HarfBuzz shaping and Noto Sans Devanagari fonts."""

from __future__ import annotations

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate
from pdf_templates import StudyDocument


class HindiTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 Hindi (हिंदी) template with Devanagari-aware labels."""

    subject_name = "Hindi"
    badge_label = "HINDI (हिंदी — पाठ्यक्रम 2026–27)"
    accent_color = COLORS.accent

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        return self._ensure_final_revision_section(
            doc,
            heading="त्वरित पुनरावृत्ति सारांश (Quick Revision Summary)",
            box_title="परीक्षा हेतु मुख्य बिंदु (Key Board Exam Points)",
        )
