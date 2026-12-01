"""Hindi PDF Template with full Devanagari HarfBuzz shaping and Noto Sans Devanagari fonts."""

from __future__ import annotations

from dataclasses import replace

from pdf_engine.core.design_system import COLORS
from pdf_engine.templates.base import SubjectTemplate, _truncate_clean
from pdf_templates import (
    DefinitionBlock,
    GrammarRuleBlock,
    QABlock,
    RevisionBoxBlock,
    StudyDocument,
    StudySection,
    TableBlock,
)


class HindiTemplate(SubjectTemplate):
    """Dedicated CBSE Class 10 Hindi (हिंदी) template with Devanagari-aware labels."""

    subject_name = "Hindi"
    badge_label = "HINDI (हिंदी — पाठ्यक्रम 2026–27)"
    accent_color = COLORS.accent

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        if not doc.sections or self._has_summary_section(doc):
            return doc

        pts: list[str] = []
        for sec in doc.sections:
            for blk in sec.blocks:
                if isinstance(blk, DefinitionBlock):
                    pts.append(f"{blk.term}: {_truncate_clean(blk.definition, 140)}")
                elif isinstance(blk, GrammarRuleBlock):
                    pts.append(f"{blk.rule} — {blk.structure}" if blk.structure else blk.rule)
                elif isinstance(blk, TableBlock) and blk.caption:
                    pts.append(f"तालिका ({blk.caption}): " + ", ".join(r[0] for r in blk.rows[:4] if r))
                elif isinstance(blk, QABlock):
                    pts.append(f"महत्वपूर्ण प्रश्न ({blk.marks or 'बोर्ड'}): {_truncate_clean(blk.question, 130)}")
                if len(pts) >= 5:
                    break
            if len(pts) >= 5:
                break

        if not pts:
            pts = self._collect_revision_points(doc)
        pts.append("उत्तर लिखते समय वर्तनी (मात्राएँ), मुख्य बिंदु व पाठ के संदर्भ का स्पष्ट उल्लेख करें।")
        new_sec = StudySection(
            heading="त्वरित पुनरावृत्ति सारांश (Quick Revision Summary)",
            blocks=[RevisionBoxBlock(title="परीक्षा हेतु मुख्य बिंदु (Key Board Exam Points)", points=pts)],
        )
        return replace(doc, sections=[*doc.sections, new_sec])
