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
        sub_low = (doc.sub_discipline or "").lower()
        is_bio = "biology" in sub_low
        is_chem = "chemistry" in sub_low
        is_phys = "physics" in sub_low
        if is_bio and not (is_chem or is_phys):
            box_title = "Biology Quick Revision & Diagram Checklist"
            reminder = "Draw neat pencil diagrams with clear labels (Stomata, Alimentary Canal, Respiratory System, Heart, Nephron)."
        elif is_chem and not (is_bio or is_phys):
            box_title = "Chemistry Quick Revision & Equations Checklist"
            reminder = "Always balance chemical equations and state physical states (s, l, g, aq) and reaction conditions."
        elif is_phys and not (is_bio or is_chem):
            box_title = "Physics Quick Revision & SI Units Check"
            reminder = "Write formulas before substituting values, state SI units, and draw neat ray/circuit diagrams."
        else:
            box_title = "Science Quick Revision & Board Exam Checklist"
            reminder = "Write balanced equations with conditions, state SI units, and draw neat labeled diagrams in pencil."

        if pts:
            summary_blocks.append(
                RevisionBoxBlock(
                    title=box_title,
                    points=[*pts, reminder],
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
