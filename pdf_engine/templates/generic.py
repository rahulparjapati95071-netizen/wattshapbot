"""Extensible Generic Subject Template (IT 402, Computer Applications, Sanskrit, and other CBSE subjects)."""

from __future__ import annotations

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate
from pdf_templates import StudyDocument


class GenericSubjectTemplate(SubjectTemplate):
    """Reusable template for Computer Applications, IT (402), Sanskrit, and additional subjects."""

    def __init__(self, subject_name: str = "CBSE Class 10") -> None:
        self.subject_name = subject_name or "CBSE Class 10"
        self.badge_label = self.subject_name.upper()
        self.accent_color = COLORS.accent

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        return self._ensure_final_revision_section(doc)
