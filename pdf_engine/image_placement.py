"""Contextual inline image placement helpers for StudyDocument sections."""

from __future__ import annotations

from dataclasses import replace

from pdf_templates import (
    BulletBlock,
    ContentBlock,
    DefinitionBlock,
    DiagramBlock,
    FormulaBlock,
    ParagraphBlock,
    ReactionBlock,
    StudyDocument,
    StudySection,
    TimelineBlock,
)


def place_diagram_inline(
    doc: StudyDocument,
    diagram: DiagramBlock,
    *,
    section_index: int | None = None,
    section_hint: str = "",
) -> StudyDocument:
    """Insert or enrich a DiagramBlock immediately beside/below its target topic explanation."""
    if not doc.sections:
        return doc

    target_idx = section_index if section_index is not None else 0
    if section_index is None and section_hint:
        hint_words = [w for w in section_hint.lower().split() if len(w) > 3]
        best_score = 0
        for idx, sec in enumerate(doc.sections):
            sec_text = f"{sec.heading} " + " ".join(
                getattr(b, "text", "") or getattr(b, "title", "") or getattr(b, "term", "")
                for b in sec.blocks[:4]
            )
            score = sum(1 for w in hint_words if w in sec_text.lower())
            if score > best_score:
                best_score = score
                target_idx = idx

    updated_sections = [StudySection(s.heading, list(s.blocks)) for s in doc.sections]
    sec = updated_sections[max(0, min(target_idx, len(updated_sections) - 1))]

    # Replace matching unpopulated DiagramBlock if present
    diag_title_low = diagram.title.lower()
    for i, blk in enumerate(sec.blocks):
        if isinstance(blk, DiagramBlock) and not blk.image_data_uri:
            if diag_title_low in blk.title.lower() or blk.title.lower() in diag_title_low:
                sec.blocks[i] = replace(
                    diagram,
                    title=blk.title or diagram.title,
                    caption=blk.caption or diagram.caption,
                    labels=blk.labels or diagram.labels,
                )
                return replace(doc, sections=updated_sections)

    insert_at = len(sec.blocks)
    for i, blk in enumerate(sec.blocks):
        if isinstance(blk, (ParagraphBlock, DefinitionBlock, FormulaBlock, ReactionBlock, TimelineBlock, BulletBlock)):
            insert_at = i + 1
            break
    sec.blocks.insert(insert_at, diagram)
    return replace(doc, sections=updated_sections)
