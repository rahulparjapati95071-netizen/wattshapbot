"""Social Science (SST) PDF Template supporting History, Geography, Political Science, and Economics."""

from __future__ import annotations

from dataclasses import replace

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate
from pdf_templates import RevisionBoxBlock, StudyDocument, StudySection


class SSTTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 Social Science (History, Geography, Pol. Sci., Economics) template."""

    subject_name = "Social Science"
    badge_label = "SOCIAL SCIENCE (SST)"
    accent_color = COLORS.secondary

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        if self._has_summary_section(doc) or not doc.sections:
            return doc

        pts = self._collect_revision_points(doc)
        if not pts:
            return doc
        pts.append("Structure 3M/5M SST answers in numbered bullet points with dates, places, and underlined key terms.")
        return replace(
            doc,
            sections=[
                *doc.sections,
                StudySection(
                    "Quick Revision & Key Terms Summary",
                    [RevisionBoxBlock("SST Board Exam Revision Points", pts)],
                ),
            ],
        )
