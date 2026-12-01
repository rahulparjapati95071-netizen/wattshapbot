"""Mathematics (Standard) PDF Template: numbered equations, step-by-step solutions, and formula summary."""

from __future__ import annotations

from dataclasses import replace

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate
from pdf_templates import FormulaBlock, RevisionBoxBlock, StudyDocument, StudySection


class MathematicsTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 Mathematics (Standard) template."""

    subject_name = "Mathematics"
    badge_label = "MATHEMATICS (STANDARD)"
    accent_color = COLORS.secondary

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        eq_counter = 1
        updated_sections: list[StudySection] = []
        for sec in doc.sections:
            new_blocks = []
            for blk in sec.blocks:
                if isinstance(blk, FormulaBlock):
                    eq_num = blk.eq_number or f"Eq. ({eq_counter})"
                    eq_counter += 1
                    new_blocks.append(replace(blk, eq_number=eq_num))
                else:
                    new_blocks.append(blk)
            updated_sections.append(StudySection(sec.heading, new_blocks))

        enriched = replace(doc, sections=updated_sections)
        if not self._has_summary_section(enriched):
            summary_blocks = []
            tbl = self._build_formula_summary_table(
                enriched, "Consolidated Mathematics Formula Reference"
            )
            if tbl is not None:
                summary_blocks.append(tbl)
            pts = self._collect_revision_points(enriched)
            if pts:
                summary_blocks.append(
                    RevisionBoxBlock(
                        title="Mathematics Board Exam Checklist",
                        points=[
                            *pts,
                            "Always state the formula before substituting values and box your final answer with units.",
                        ],
                    )
                )
            if summary_blocks:
                enriched = replace(
                    enriched,
                    sections=[
                        *enriched.sections,
                        StudySection("Quick Formula Sheet & Revision Summary", summary_blocks),
                    ],
                )
        return enriched
