"""Base SubjectTemplate and shared document enrichment helpers."""

from __future__ import annotations

from dataclasses import replace

from math_renderer import latex_to_clean_unicode
from pdf_engine.core.design_system import COLORS, RGB
from pdf_engine.core.layout_manager import draw_section_heading, render_block
from pdf_engine.core.page_manager import AcademicPDF
from pdf_templates import (
    ContentBlock,
    DefinitionBlock,
    DiagramBlock,
    ExamTipBlock,
    FormulaBlock,
    GrammarRuleBlock,
    LetterFormatBlock,
    QABlock,
    ReactionBlock,
    RevisionBoxBlock,
    StudyDocument,
    StudySection,
    SubheadingBlock,
    TableBlock,
    TimelineBlock,
    WarningBlock,
)


def _truncate_clean(text: str, limit: int = 160) -> str:
    """Truncate text cleanly at a word boundary without slicing mid-word."""
    s = " ".join((text or "").split())
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(".,;:")
    return (cut or s[:limit]) + "..."


def _estimate_first_block_keep_mm(block: ContentBlock | None, second_block: ContentBlock | None = None) -> float:
    """Estimate vertical space needed so a section heading never orphans before its first block."""
    target = second_block if isinstance(block, SubheadingBlock) and second_block is not None else block
    extra = 12.0 if isinstance(block, SubheadingBlock) else 0.0
    if target is None:
        return 36.0
    if isinstance(target, DiagramBlock):
        return 118.0 + extra
    if isinstance(target, (LetterFormatBlock, QABlock, TableBlock, TimelineBlock)):
        return 66.0 + extra
    if isinstance(target, RevisionBoxBlock):
        return 78.0 + extra
    if isinstance(target, (FormulaBlock, ReactionBlock, DefinitionBlock, GrammarRuleBlock, ExamTipBlock, WarningBlock)):
        return 50.0 + extra
    return 40.0 + extra


class SubjectTemplate:
    """Base template controlling branding, section preparation, and block rendering."""

    subject_name: str = "CBSE Class 10"
    badge_label: str = "CBSE CLASS 10"
    accent_color: RGB = COLORS.accent

    def prepare_document(self, doc: StudyDocument) -> StudyDocument:
        """Return an enriched copy of StudyDocument with final revision summary when appropriate."""
        return self._ensure_final_revision_section(doc)

    def render_section(self, pdf: AcademicPDF, index: int, section: StudySection) -> None:
        """Render a single StudySection using the template's accent color."""
        first_block = section.blocks[0] if section.blocks else None
        second_block = section.blocks[1] if len(section.blocks) > 1 else None
        min_keep = _estimate_first_block_keep_mm(first_block, second_block)
        draw_section_heading(pdf, index, section.heading, accent_color=self.accent_color, min_space_mm=min_keep)
        for block in section.blocks:
            render_block(pdf, block, accent_color=self.accent_color)

    def _has_summary_section(self, doc: StudyDocument) -> bool:
        for sec in doc.sections:
            low = sec.heading.lower()
            if any(k in low for k in ("revision summary", "quick revision", "formula sheet", "पुनरावृत्ति", "सारांश")):
                return True
            if any(isinstance(b, RevisionBoxBlock) for b in sec.blocks):
                return True
        return False

    def _collect_revision_points(self, doc: StudyDocument) -> list[str]:
        """Extract concise high-yield revision points directly from the document's own blocks."""
        points: list[str] = []
        for sec in doc.sections:
            for blk in sec.blocks:
                if isinstance(blk, DefinitionBlock):
                    points.append(f"{blk.term}: {_truncate_clean(blk.definition, 160)}")
                elif isinstance(blk, FormulaBlock):
                    points.append(f"{blk.name}: {latex_to_clean_unicode(blk.latex)}")
                elif isinstance(blk, ReactionBlock):
                    points.append(f"{blk.name}: {latex_to_clean_unicode(blk.equation)}")
                elif isinstance(blk, ExamTipBlock):
                    points.append(f"{blk.title}: {_truncate_clean(blk.content, 160)}")
                if len(points) >= 6:
                    return points
        if not points:
            for sec in doc.sections[:5]:
                points.append(f"Review key concepts and solved questions from: {sec.heading}")
        return points

    def _ensure_final_revision_section(
        self,
        doc: StudyDocument,
        *,
        heading: str = "Quick Revision Summary",
        box_title: str = "Last-Minute Board Revision Checklist",
    ) -> StudyDocument:
        if not doc.sections or self._has_summary_section(doc):
            return doc
        pts = self._collect_revision_points(doc)
        if not pts:
            return doc
        new_sec = StudySection(heading=heading, blocks=[RevisionBoxBlock(title=box_title, points=pts)])
        return replace(doc, sections=[*doc.sections, new_sec])

    @staticmethod
    def _collect_formula_rows(doc: StudyDocument) -> list[list[str]]:
        rows: list[list[str]] = []
        for sec in doc.sections:
            for blk in sec.blocks:
                if isinstance(blk, FormulaBlock):
                    rows.append([
                        blk.eq_number or "-",
                        blk.name,
                        latex_to_clean_unicode(blk.latex),
                        blk.note or "-",
                    ])
                elif isinstance(blk, QABlock) and blk.formula:
                    rows.append([
                        "-",
                        blk.question[:45] + ("..." if len(blk.question) > 45 else ""),
                        latex_to_clean_unicode(blk.formula),
                        blk.marks or "-",
                    ])
        return rows

    @staticmethod
    def _build_formula_summary_table(doc: StudyDocument, caption: str) -> TableBlock | None:
        rows = SubjectTemplate._collect_formula_rows(doc)
        if len(rows) < 2:
            return None
        return TableBlock(
            headers=["Ref.", "Formula / Concept", "Expression", "Key Note"],
            rows=rows[:14],
            caption=caption,
        )
