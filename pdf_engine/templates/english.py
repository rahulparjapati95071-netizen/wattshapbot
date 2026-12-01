"""English PDF Template: Grammar rules, Literature notes, Letter formats, and Q&A."""

from __future__ import annotations

from dataclasses import replace

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate
from pdf_templates import RevisionBoxBlock, StudyDocument, StudySection


class EnglishTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 English Language & Literature template."""

    subject_name = "English"
    badge_label = "ENGLISH (LANGUAGE & LITERATURE)"
    accent_color = COLORS.primary

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        if self._has_summary_section(doc) or not doc.sections:
            return doc

        pts = self._collect_revision_points(doc)
        if not pts:
            return doc
        pts.append("Keep formal letters within the prescribed format and support literature answers with text references.")
        return replace(
            doc,
            sections=[
                *doc.sections,
                StudySection(
                    "Quick Revision & Writing Format Checklist",
                    [RevisionBoxBlock("English Exam Checklist", pts)],
                ),
            ],
        )
