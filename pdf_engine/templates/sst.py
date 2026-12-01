"""Social Science (SST) PDF Template supporting History, Geography, Political Science, and Economics."""

from __future__ import annotations

from dataclasses import replace

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate, _truncate_clean
from pdf_templates import DefinitionBlock, QABlock, RevisionBoxBlock, StudyDocument, StudySection, TimelineBlock


class SSTTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 Social Science (History, Geography, Pol. Sci., Economics) template."""

    subject_name = "Social Science"
    badge_label = "SOCIAL SCIENCE (SST)"
    accent_color = COLORS.secondary

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        if self._has_summary_section(doc) or not doc.sections:
            return doc

        # Prioritize key chronological milestones across the whole timeline + key terms + exam focus
        pts: list[str] = []
        for sec in doc.sections:
            for blk in sec.blocks:
                if isinstance(blk, TimelineBlock) and blk.events:
                    evs = blk.events
                    if len(evs) <= 5:
                        picked = evs
                    else:
                        # Sample evenly so early, middle, and final unification/climax dates all appear
                        idxs = sorted({0, 2, len(evs) // 2, len(evs) - 3, len(evs) - 2, len(evs) - 1})
                        picked = [evs[i] for i in idxs if 0 <= i < len(evs)]
                    for yr, ev in picked[:5]:
                        pts.append(f"{yr}: {_truncate_clean(ev, 115)}")
                elif isinstance(blk, DefinitionBlock):
                    pts.append(f"{blk.term}: {_truncate_clean(blk.definition, 110)}")
                elif isinstance(blk, QABlock):
                    pts.append(f"Exam Focus ({blk.marks or 'PYQ'}): {_truncate_clean(blk.question, 120)}")
                if len(pts) >= 7:
                    break
            if len(pts) >= 7:
                break

        if not pts:
            pts = self._collect_revision_points(doc)
        if not pts:
            return doc
        pts.append("Structure 3M/5M SST answers in numbered points with exact dates, treaties, personalities, and key terms.")
        return replace(
            doc,
            sections=[
                *doc.sections,
                StudySection(
                    "Quick Revision & Key Dates Summary",
                    [RevisionBoxBlock("SST Board Exam Revision Sheet", pts)],
                ),
            ],
        )
