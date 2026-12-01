"""Science PDF Template: Physics formulas, Chemistry reactions, Biology diagrams, and units."""

from __future__ import annotations

from dataclasses import replace

from math_renderer import latex_to_clean_unicode
from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate
from pdf_templates import (
    ReactionBlock,
    RevisionBoxBlock,
    StudyDocument,
    StudySection,
    TableBlock,
)


class ScienceTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 Science (Physics, Chemistry & Biology) template."""

    subject_name = "Science"
    badge_label = "SCIENCE (PHYSICS • CHEMISTRY • BIOLOGY)"
    accent_color = COLORS.accent

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        if self._has_summary_section(doc) or not doc.sections:
            return doc

        summary_blocks = []
        rxn_rows: list[list[str]] = []
        for sec in doc.sections:
            for blk in sec.blocks:
                if isinstance(blk, ReactionBlock):
                    rxn_rows.append([
                        blk.name,
                        latex_to_clean_unicode(blk.equation),
                        blk.conditions or "Standard conditions",
                    ])

        if rxn_rows:
            summary_blocks.append(
                TableBlock(
                    headers=["Reaction", "Balanced Chemical Equation", "Conditions"],
                    rows=rxn_rows[:10],
                    caption="Key Balanced Chemical Equations",
                )
            )
        else:
            f_tbl = self._build_formula_summary_table(doc, "Key Physics & Science Formulas")
            if f_tbl is not None:
                summary_blocks.append(f_tbl)

        pts = self._collect_revision_points(doc)
        if pts:
            summary_blocks.append(
                RevisionBoxBlock(
                    title="Science Quick Revision & SI Units Check",
                    points=[
                        *pts,
                        "Write balanced equations with physical states / conditions and draw neat labeled diagrams in pencil.",
                    ],
                )
            )

        if not summary_blocks:
            return doc

        return replace(
            doc,
            sections=[
                *doc.sections,
                StudySection("Quick Revision Summary", summary_blocks),
            ],
        )
