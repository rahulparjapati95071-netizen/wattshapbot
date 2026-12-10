"""Structured JSON chapter generator + conversion to StudyDocument with block-anchored visuals."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from ai_engine.model_router import ModelRouter
from ai_engine.prompt_manager import get_prompt_template
from ai_engine.schemas import StructuredStudyChapterSchema, VisualRequirementSchema
from config import AppConfig
from pdf_templates import (
    BulletBlock,
    ContentBlock,
    DefinitionBlock,
    DiagramBlock,
    ExamTipBlock,
    FormulaBlock,
    ParagraphBlock,
    QABlock,
    ReactionBlock,
    RevisionBoxBlock,
    StudyDocument,
    StudySection,
    SubheadingBlock,
    TableBlock,
    WarningBlock,
    detect_document_type,
    detect_sub_discipline,
    detect_subject,
)
from security.sanitizer import sanitize_untrusted_text

logger = logging.getLogger("study_coach_bot.content_generator")


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    cleaned = (raw or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def generate_structured_chapter(
    topic: str,
    *,
    subject: str = "",
    language: str = "English",
    source_context: str = "",
    rag_context: str = "",
    cfg: AppConfig | None = None,
    router: ModelRouter | None = None,
) -> tuple[StructuredStudyChapterSchema | None, str, str]:
    """Generate and Pydantic-validate structured CBSE Class 10 chapter content.

    Returns (schema_or_None, prompt_version, model_version).
    """
    active_cfg = cfg or AppConfig.from_env()
    active_router = router or ModelRouter(active_cfg)
    prompt_spec = get_prompt_template("structured_chapter_notes", cfg=active_cfg)

    subj = subject or detect_subject(topic)
    combined_ctx = "\n\n".join(
        p
        for p in (
            f"Trusted RAG Knowledge:\n{sanitize_untrusted_text(rag_context, max_chars=5000)}" if rag_context.strip() else "",
            f"Student Reference Material:\n{sanitize_untrusted_text(source_context, max_chars=3500)}" if source_context.strip() else "",
        )
        if p
    )
    schema_hint = (
        '{"title": "...", "class_level": "Class 10", "subject": "...", "chapter": "...", '
        '"language": "English", "learning_objectives": ["..."], "introduction": "...", '
        '"topic_explanations": [{"block_id": "t1", "heading": "...", "explanation": "...", '
        '"step_by_step_process": ["..."], "visual_requirement": {"topic": "...", "search_query": "...", '
        '"image_type": "labelled_diagram|concept_diagram|flowchart|photograph", "required_labels": ["..."], "priority": "high"}}], '
        '"definitions": [{"term": "...", "definition": "...", "example": "..."}], '
        '"formulas": [{"name": "...", "latex": "...", "note": "..."}], '
        '"reactions": [{"name": "...", "equation": "...", "conditions": "...", "explanation": "..."}], '
        '"tables": [{"caption": "...", "headers": ["..."], "rows": [["..."]]}], '
        '"image_requirements": [{"topic": "...", "search_query": "...", "image_type": "labelled_diagram", "required_labels": ["..."], "priority": "high"}], '
        '"common_mistakes": ["..."], "important_exam_points": ["..."], '
        '"short_answer_questions": [{"marks": "3M", "question": "...", "steps": ["..."], "answer": "...", "is_verified_pyq": false}], '
        '"revision_summary": ["..."]}'
    )
    prompt = (
        prompt_spec.template.format(
            topic=topic,
            subject=subj,
            language=language,
            context_block=combined_ctx,
        )
        + f"\nJSON structure template (use exact field names): {schema_hint}"
    )

    try:
        res = active_router.generate(prompt, json_mode=True)
        parsed = _extract_json_object(res.text)
        if parsed is not None:
            if not parsed.get("title"):
                parsed["title"] = f"CBSE Class 10 {subj} - {topic}"
            validated = StructuredStudyChapterSchema.model_validate(parsed)
            return validated, prompt_spec.version, res.model_version
    except Exception:
        logger.warning("Structured chapter generation fallback triggered for '%s'", topic, exc_info=True)
    return None, prompt_spec.version, ""


def structured_chapter_to_study_document(chapter: StructuredStudyChapterSchema) -> StudyDocument:
    """Convert StructuredStudyChapterSchema into renderable StudyDocument with inline DiagramBlock anchors."""
    sections: list[StudySection] = []

    if chapter.learning_objectives:
        sections.append(
            StudySection(
                heading="Learning Objectives",
                blocks=[BulletBlock(items=list(chapter.learning_objectives))],
            )
        )

    for idx, topic_exp in enumerate(chapter.topic_explanations, start=1):
        blocks: list[ContentBlock] = [ParagraphBlock(text=topic_exp.explanation)]
        if topic_exp.step_by_step_process:
            blocks.append(SubheadingBlock(title="Step-by-Step Process"))
            blocks.append(
                BulletBlock(items=[f"{i}. {s}" for i, s in enumerate(topic_exp.step_by_step_process, start=1)])
            )
        if topic_exp.visual_requirement is not None:
            vr = topic_exp.visual_requirement
            blocks.append(
                DiagramBlock(
                    title=vr.topic,
                    diagram_key=vr.search_query,
                    caption=f"{vr.topic} ({vr.image_type.replace('_', ' ')})",
                    labels=list(vr.required_labels),
                )
            )
        sections.append(StudySection(heading=f"{idx}. {topic_exp.heading}", blocks=blocks))

    if chapter.definitions or chapter.important_terminology:
        def_blocks: list[ContentBlock] = [
            DefinitionBlock(term=d.term, definition=d.definition, example=d.example)
            for d in [*chapter.definitions, *chapter.important_terminology]
        ]
        sections.append(StudySection(heading="Key Definitions & Terminology", blocks=def_blocks))

    if chapter.formulas or chapter.reactions:
        eq_blocks: list[ContentBlock] = []
        for f in chapter.formulas:
            eq_blocks.append(FormulaBlock(name=f.name, latex=f.latex, note=f.note))
        for r in chapter.reactions:
            eq_blocks.append(
                ReactionBlock(name=r.name, equation=r.equation, conditions=r.conditions, explanation=r.explanation)
            )
        sections.append(StudySection(heading="Key Formulas & Equations", blocks=eq_blocks))

    if chapter.tables:
        sections.append(
            StudySection(
                heading="Comparison & Reference Tables",
                blocks=[TableBlock(headers=t.headers, rows=t.rows, caption=t.caption) for t in chapter.tables if t.headers and t.rows],
            )
        )

    # Attach any standalone image_requirements near matching sections or dedicated visual section
    existing_diag_titles = {
        blk.title.lower()
        for sec in sections
        for blk in sec.blocks
        if isinstance(blk, DiagramBlock)
    }
    for vr in chapter.image_requirements:
        if vr.topic.lower() in existing_diag_titles:
            continue
        diag = DiagramBlock(
            title=vr.topic,
            diagram_key=vr.search_query,
            caption=f"{vr.topic}",
            labels=list(vr.required_labels),
        )
        placed = False
        for sec in sections:
            if vr.target_section_heading and vr.target_section_heading.lower() in sec.heading.lower():
                sec.blocks.append(diag)
                placed = True
                break
            if any(w in sec.heading.lower() for w in vr.topic.lower().split() if len(w) > 3):
                sec.blocks.append(diag)
                placed = True
                break
        if not placed and sections:
            sections[0].blocks.append(diag)

    qa_items = [*chapter.examples, *chapter.mcqs, *chapter.short_answer_questions, *chapter.long_answer_questions]
    if qa_items:
        qa_blocks: list[ContentBlock] = []
        for q in qa_items:
            tag = "Verified CBSE PYQ" if q.is_verified_pyq else "Practice Question"
            q_text = f"[{tag}] {q.question}"
            if q.options:
                q_text += "\n" + "  ".join(q.options)
            ans_text = q.answer + (f"\n{q.explanation}" if q.explanation else "") + f"\nSource: {q.source_reference}"
            qa_blocks.append(QABlock(marks=q.marks, question=q_text, steps=list(q.steps), answer=ans_text))
        sections.append(StudySection(heading="Practice Questions & Board Prep", blocks=qa_blocks))

    tips_blocks: list[ContentBlock] = []
    for err in chapter.common_mistakes:
        tips_blocks.append(WarningBlock(title="Common Mistake to Avoid", content=err))
    for tip in chapter.important_exam_points:
        tips_blocks.append(ExamTipBlock(title="CBSE Exam Point", content=tip))
    if chapter.revision_summary:
        tips_blocks.append(RevisionBoxBlock(title="Quick Revision Summary", points=list(chapter.revision_summary)))
    if tips_blocks:
        sections.append(StudySection(heading="Exam Tips & Quick Revision", blocks=tips_blocks))

    subj = chapter.subject or detect_subject(chapter.title)
    sub_disc = chapter.sub_discipline or detect_sub_discipline(chapter.title, subj)
    doc_type = chapter.document_type or detect_document_type(chapter.title)
    return StudyDocument(
        title=chapter.title,
        subject=subj,
        sub_discipline=sub_disc,
        document_type=doc_type,
        overview=chapter.introduction,
        sections=sections,
    )
