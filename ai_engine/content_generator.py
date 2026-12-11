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
    TimelineBlock,
    WarningBlock,
    detect_document_type,
    detect_sub_discipline,
    detect_subject,
    clean_inline_prose,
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


_PLACEHOLDER_VISUAL_RE = re.compile(r"^(?:none|n/?a|null|nil|no\s+diagram|not\s+required)$", re.IGNORECASE)


def _is_valid_visual_req(vr: VisualRequirementSchema | None) -> bool:
    if vr is None:
        return False
    t = (vr.topic or "").strip()
    q = (vr.search_query or "").strip()
    if not t or _PLACEHOLDER_VISUAL_RE.match(t):
        return False
    if _PLACEHOLDER_VISUAL_RE.match(q) and not vr.required_labels:
        return False
    return True


def _clean_step_item(step: str) -> str:
    cleaned = clean_inline_prose(step)
    return re.sub(r"^(?:\d+\.\s*|step\s*\d+\s*[:.\-]\s*)+", "", cleaned, flags=re.IGNORECASE).strip() or cleaned


def structured_chapter_to_study_document(chapter: StructuredStudyChapterSchema) -> StudyDocument:
    """Convert StructuredStudyChapterSchema into renderable StudyDocument with inline DiagramBlock anchors."""
    sections: list[StudySection] = []
    subj = detect_subject(chapter.title, chapter.introduction, explicit=chapter.subject)
    sub_disc = chapter.sub_discipline or detect_sub_discipline(subj, chapter.title, chapter.introduction)
    doc_type = chapter.document_type or detect_document_type(chapter.title)

    if chapter.learning_objectives or chapter.chapter_checklist:
        obj_blocks: list[ContentBlock] = []
        if chapter.learning_objectives:
            obj_blocks.append(SubheadingBlock(title="Learning Objectives"))
            obj_blocks.append(BulletBlock(items=[clean_inline_prose(x) for x in chapter.learning_objectives if x]))
        if chapter.chapter_checklist:
            obj_blocks.append(SubheadingBlock(title="Chapter Syllabus & Topic Checklist"))
            obj_blocks.append(BulletBlock(items=[f"[ ] {clean_inline_prose(item)}" for item in chapter.chapter_checklist if item]))
        sections.append(
            StudySection(
                heading="Learning Objectives & Syllabus Checklist",
                blocks=obj_blocks,
            )
        )

    for idx, topic_exp in enumerate(chapter.topic_explanations, start=1):
        blocks: list[ContentBlock] = []
        if topic_exp.subtopics:
            blocks.append(SubheadingBlock(title="Subtopics Covered: " + " | ".join(clean_inline_prose(s) for s in topic_exp.subtopics[:5])))
        if topic_exp.explanation:
            for para in [p.strip() for p in topic_exp.explanation.split("\n\n") if p.strip()]:
                blocks.append(ParagraphBlock(text=clean_inline_prose(para)))
        if topic_exp.step_by_step_process:
            blocks.append(SubheadingBlock(title="Step-by-Step Mechanism / Breakdown"))
            blocks.append(
                BulletBlock(items=[f"{i}. {_clean_step_item(s)}" for i, s in enumerate(topic_exp.step_by_step_process, start=1)])
            )
        if topic_exp.examples:
            blocks.append(SubheadingBlock(title="Examples & Real-World Connections"))
            blocks.append(BulletBlock(items=[clean_inline_prose(e) for e in topic_exp.examples if e]))
        if topic_exp.key_terms:
            blocks.append(SubheadingBlock(title="Key Terms in This Section"))
            blocks.append(BulletBlock(items=[clean_inline_prose(k) for k in topic_exp.key_terms if k]))
        if _is_valid_visual_req(topic_exp.visual_requirement):
            vr = topic_exp.visual_requirement
            assert vr is not None
            blocks.append(
                DiagramBlock(
                    title=vr.topic,
                    diagram_key=vr.search_query,
                    caption=f"{vr.topic} ({vr.image_type.replace('_', ' ')})",
                    labels=list(vr.required_labels),
                )
            )
        clean_h = re.sub(r"^\d+\.\s*", "", (topic_exp.heading or "").strip()) or f"Topic {idx}"
        sections.append(StudySection(heading=clean_inline_prose(clean_h) or clean_h, blocks=blocks))

    if chapter.definitions or chapter.important_terminology:
        def_blocks: list[ContentBlock] = [
            DefinitionBlock(
                term=clean_inline_prose(d.term) or d.term,
                definition=clean_inline_prose(d.definition),
                example=clean_inline_prose(d.example),
            )
            for d in [*chapter.definitions, *chapter.important_terminology]
        ]
        sections.append(StudySection(heading="Key Definitions & Terminology", blocks=def_blocks))

    if chapter.formulas or chapter.reactions:
        eq_blocks: list[ContentBlock] = []
        for f in chapter.formulas:
            eq_blocks.append(FormulaBlock(name=clean_inline_prose(f.name) or f.name, latex=f.latex, note=clean_inline_prose(f.note)))
        for r in chapter.reactions:
            eq_blocks.append(
                ReactionBlock(name=clean_inline_prose(r.name) or r.name, equation=r.equation, conditions=clean_inline_prose(r.conditions), explanation=clean_inline_prose(r.explanation))
            )
        sections.append(StudySection(heading="Key Formulas & Equations", blocks=eq_blocks))

    if chapter.timelines and subj == "Social Science":
        tl_blocks: list[ContentBlock] = [
            TimelineBlock(
                title=clean_inline_prose(tl.title) or tl.title,
                events=[(clean_inline_prose(ev.year), clean_inline_prose(ev.event)) for ev in tl.events if ev.year or ev.event],
            )
            for tl in chapter.timelines
            if tl.events
        ]
        if tl_blocks:
            sections.append(StudySection(heading="Important Dates & Chronological Timeline", blocks=tl_blocks))

    if chapter.tables:
        tbl_blocks = [
            TableBlock(
                headers=[clean_inline_prose(h) for h in t.headers],
                rows=[[clean_inline_prose(c) for c in r] for r in t.rows],
                caption=clean_inline_prose(t.caption),
            )
            for t in chapter.tables
            if t.headers and t.rows
        ]
        if tbl_blocks:
            sections.append(StudySection(heading="Comparison & Reference Tables", blocks=tbl_blocks))

    if chapter.important_ncert_facts or chapter.real_world_examples:
        fact_blocks: list[ContentBlock] = []
        if chapter.important_ncert_facts:
            fact_blocks.append(SubheadingBlock(title="Important NCERT Facts"))
            fact_blocks.append(BulletBlock(items=[clean_inline_prose(x) for x in chapter.important_ncert_facts if x]))
        if chapter.real_world_examples:
            fact_blocks.append(SubheadingBlock(title="Real-World Applications & Connections"))
            fact_blocks.append(BulletBlock(items=[clean_inline_prose(x) for x in chapter.real_world_examples if x]))
        sections.append(StudySection(heading="NCERT Key Facts & Applications", blocks=fact_blocks))

    # Attach any standalone image_requirements near matching sections or dedicated visual section
    existing_diag_titles = {
        blk.title.lower()
        for sec in sections
        for blk in sec.blocks
        if isinstance(blk, DiagramBlock)
    }
    for vr in chapter.image_requirements:
        if not _is_valid_visual_req(vr):
            continue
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
            target_idx = 1 if len(sections) > 1 and "objective" in sections[0].heading.lower() else 0
            sections[target_idx].blocks.append(diag)

    qa_items = [*chapter.examples, *chapter.mcqs, *chapter.short_answer_questions, *chapter.long_answer_questions]
    if qa_items:
        qa_blocks: list[ContentBlock] = []
        for q in qa_items:
            tag = "Verified CBSE PYQ" if q.is_verified_pyq else "Practice Question"
            q_text = f"[{tag}] {clean_inline_prose(q.question)}"
            if q.options:
                q_text += "\n" + "  ".join(clean_inline_prose(o) for o in q.options)
            ans_text = clean_inline_prose(q.answer) + (f"\n{clean_inline_prose(q.explanation)}" if q.explanation else "") + f"\nSource: {q.source_reference}"
            qa_blocks.append(QABlock(marks=q.marks, question=q_text, steps=[_clean_step_item(st) for st in q.steps], answer=ans_text))
        sections.append(StudySection(heading="Practice Questions & Board Prep", blocks=qa_blocks))

    tips_blocks: list[ContentBlock] = []
    for err in chapter.common_mistakes:
        tips_blocks.append(WarningBlock(title="Common Mistake to Avoid", content=clean_inline_prose(err)))
    for conf in chapter.frequently_confused_concepts:
        tips_blocks.append(WarningBlock(title="Frequently Confused Concept", content=clean_inline_prose(conf)))
    for tip in chapter.important_exam_points:
        tips_blocks.append(ExamTipBlock(title="CBSE Exam Point", content=clean_inline_prose(tip)))
    if chapter.chapter_summary:
        tips_blocks.append(RevisionBoxBlock(title="Chapter Summary", points=[clean_inline_prose(p) for p in chapter.chapter_summary if p]))
    if chapter.revision_summary:
        tips_blocks.append(RevisionBoxBlock(title="Last-Minute Revision Sheet", points=[clean_inline_prose(p) for p in chapter.revision_summary if p]))
    if tips_blocks:
        sections.append(StudySection(heading="Exam Tips, Summary & Last-Minute Revision", blocks=tips_blocks))

    return StudyDocument(
        title=clean_inline_prose(chapter.title) or chapter.title,
        subject=subj,
        sub_discipline=sub_disc,
        document_type=doc_type,
        overview=clean_inline_prose(chapter.introduction),
        sections=sections,
    )
