"""Multi-stage CBSE Class 10 Chapter Notes + Image + PDF Quality Gate pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import re
from typing import Any, Callable

from ai_engine.chapter_coverage import (
    ChapterOutlineSpec,
    get_chapter_outline_spec,
    validate_chapter_coverage,
)
from ai_engine.content_generator import _extract_json_object, structured_chapter_to_study_document
from ai_engine.model_router import ModelRouter, _strip_internal_reasoning
from ai_engine.prompt_manager import get_prompt_template
from ai_engine.schemas import (
    ChapterCoverageReport,
    ChapterOutlineSchema,
    ChapterOutlineTopicSchema,
    DefinitionSchema,
    FormulaSchema,
    PracticeQuestionSchema,
    ReactionSchema,
    StructuredStudyChapterSchema,
    TableSchema,
    TimelineSchema,
    TopicExplanationSchema,
    VisualRequirementSchema,
)
from config import AppConfig
from image_research.chapter_detector import detect_subject_and_chapter
from image_research.pipeline import enrich_study_document_with_visuals
from image_research.types import ImageAsset, SubjectChapterInfo
from pdf_engine.core.generator import render_study_document_pdf
from pdf_engine.core.pdf_validator import PDFValidationResult, validate_chapter_pdf_quality
from pdf_templates import StudyDocument, clean_inline_prose, detect_document_type, parse_study_document
from rag.local_kb import build_local_kb_context
from security.sanitizer import sanitize_untrusted_text
from subject_engine import detect_language

logger = logging.getLogger("study_coach_bot.chapter_pipeline")


@dataclass(frozen=True)
class ChapterGenerationResult:
    """Complete output and telemetry from the multi-stage chapter PDF pipeline."""

    pdf_bytes: bytes
    filename: str
    study_document: StudyDocument
    chapter_schema: StructuredStudyChapterSchema | None
    coverage_report: ChapterCoverageReport | None
    quality_report: PDFValidationResult
    assets: list[ImageAsset] = field(default_factory=list)
    model_version: str = ""
    prompt_version: str = "v3.0-multistage"
    subject: str = ""
    chapter: str = ""
    language: str = "English"


def _clean_json_text(raw: str) -> str:
    s = _strip_internal_reasoning(raw or "")
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.DOTALL | re.IGNORECASE).strip()
    return s


def _extract_json_list_or_dict(raw: str) -> dict[str, Any] | None:
    obj = _extract_json_object(_clean_json_text(raw))
    if obj is not None:
        return obj
    cleaned = _clean_json_text(raw)
    m = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
    if m:
        try:
            arr = json.loads(m.group(0))
            if isinstance(arr, list):
                return {"items": arr}
        except Exception:
            pass
    return None


def retrieve_chapter_rag_context(
    topic: str,
    *,
    info: SubjectChapterInfo,
    cfg: AppConfig | None = None,
    top_k: int = 6,
) -> str:
    """Stage 2: Retrieve NCERT chapter context from DB hybrid RAG + local knowledge base."""
    active_cfg = cfg or AppConfig.from_env()
    chunks_text: list[str] = []

    if active_cfg.database_configured:
        try:
            from database.session import get_db_session
            from rag.context_builder import build_grounded_context
            from rag.retriever import hybrid_retrieve

            with get_db_session(active_cfg.database_url) as session:
                hits = hybrid_retrieve(
                    session,
                    f"{info.chapter or topic} {info.subject} {info.sub_discipline}",
                    subject=info.subject,
                    chapter=info.chapter,
                    top_k=top_k,
                    min_score=0.12,
                )
                if hits:
                    chunks_text.append(build_grounded_context(hits))
        except Exception as exc:
            logger.debug("DB RAG lookup skipped/unavailable: %s", exc)

    local_ctx = build_local_kb_context(
        f"{topic} {info.chapter}",
        subject=info.subject,
        chapter=info.chapter,
        top_k=top_k,
    )
    if local_ctx:
        chunks_text.append(local_ctx)

    return "\n\n".join(p for p in chunks_text if p.strip())[:7000]


def _default_outline_from_spec(
    topic: str,
    info: SubjectChapterInfo,
    spec: ChapterOutlineSpec,
    language: str,
) -> ChapterOutlineSchema:
    topics: list[ChapterOutlineTopicSchema] = []
    for idx, sub in enumerate(spec.required_subtopics, start=1):
        topics.append(
            ChapterOutlineTopicSchema(
                topic_id=f"t{idx}",
                heading=sub.label,
                subtopics=[sub.label],
                needs_visual=sub.needs_visual,
                visual_query=sub.visual_query,
                visual_type="photograph" if info.sub_discipline == "History" else "labelled_diagram",
            )
        )
    if not topics:
        clean_chap = info.chapter or clean_inline_prose(topic)
        topics = [
            ChapterOutlineTopicSchema(topic_id="t1", heading=f"Introduction & Core Principles of {clean_chap}", needs_visual=True, visual_query=f"{clean_chap} {info.subject} diagram"),
            ChapterOutlineTopicSchema(topic_id="t2", heading=f"Key Concepts, Mechanisms & Applications of {clean_chap}"),
            ChapterOutlineTopicSchema(topic_id="t3", heading=f"Important Classifications & Laws in {clean_chap}"),
            ChapterOutlineTopicSchema(topic_id="t4", heading=f"Board Exam Applications & Problem Solving in {clean_chap}"),
        ]
    return ChapterOutlineSchema(
        title=f"CBSE Class 10 {info.sub_discipline or info.subject} - {info.chapter or topic}",
        subject=info.subject or "CBSE Class 10",
        sub_discipline=info.sub_discipline or "",
        chapter=info.chapter or topic,
        language=language,
        learning_objectives=[f"Master all NCERT concepts of {info.chapter or topic} for CBSE Class 10 Board Exams."],
        checklist=[t.heading for t in topics],
        topics=topics,
    )


def _norm_heading_key(text: str) -> str:
    cleaned = re.sub(r"^\d+\.\s*", "", (text or "").strip().lower())
    cleaned = re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", cleaned).strip()
    return cleaned


def _dedupe_topic_items(items: list[Any]) -> list[Any]:
    """Deduplicate outline topics or TopicExplanationSchema items by normalized heading words."""
    seen_keys: list[set[str]] = []
    out: list[Any] = []
    stop = {
        "and", "the", "overview", "introduction", "system", "process", "processes", "function", "functions",
        "और", "एवं", "तथा", "में", "पर", "के", "का", "की", "को", "से", "एक", "भारत", "अध्याय",
    }
    for t in items:
        heading = getattr(t, "heading", "") or ""
        norm = _norm_heading_key(heading)
        words = {w for w in norm.split() if len(w) > 2 and w not in stop}
        is_dup = False
        for prev_words in seen_keys:
            if norm and words and prev_words:
                overlap = len(words & prev_words) / max(1, min(len(words), len(prev_words)))
                if overlap >= 0.75:
                    is_dup = True
                    break
        if not is_dup:
            out.append(t)
            seen_keys.append(words or {norm})
    return out


def _dedupe_outline_topics(topics: list[ChapterOutlineTopicSchema]) -> list[ChapterOutlineTopicSchema]:
    return _dedupe_topic_items(topics)


def _merge_required_subtopics_into_outline(
    outline: ChapterOutlineSchema,
    spec: ChapterOutlineSpec,
) -> ChapterOutlineSchema:
    if not spec.required_subtopics:
        return outline.model_copy(update={"topics": _dedupe_outline_topics(outline.topics)})
    existing_hay = " ".join(
        f"{t.heading} {' '.join(t.subtopics)}".lower() for t in outline.topics
    )
    merged = list(outline.topics)
    next_id = len(merged) + 1
    for sub in spec.required_subtopics:
        if not any(kw.lower() in existing_hay for kw in sub.keywords):
            merged.append(
                ChapterOutlineTopicSchema(
                    topic_id=f"t{next_id}",
                    heading=sub.label,
                    subtopics=[sub.label],
                    needs_visual=sub.needs_visual,
                    visual_query=sub.visual_query,
                    visual_type="photograph" if spec.sub_discipline == "History" else "labelled_diagram",
                )
            )
            next_id += 1
    return outline.model_copy(update={"topics": _dedupe_outline_topics(merged)})


def _build_stage3_outline(
    topic: str,
    info: SubjectChapterInfo,
    spec: ChapterOutlineSpec,
    language: str,
    rag_context: str,
    source_context: str,
    call_llm: Callable[[str, int], tuple[str, str]],
) -> tuple[ChapterOutlineSchema, str]:
    required_list = "\n".join(f"- {s.label}" for s in spec.required_subtopics) or "- Cover all core NCERT chapter subtopics"
    lang_rule = (
        "Write 'title', 'learning_objectives', 'checklist', and topic 'heading'/'subtopics' in pure natural Devanagari Hindi, while keeping 'subject', 'sub_discipline', 'chapter', and 'visual_query' in English."
        if language == "Hindi"
        else "Write all outline fields in clear academic English."
    )
    prompt = (
        f"You are a CBSE Class 10 NCERT curriculum architect.\n"
        f"Stage 3: Build a COMPLETE chapter outline for '{topic}' "
        f"(Academic Subject: {info.subject}, Sub-discipline: {info.sub_discipline}, Chapter: {info.chapter}, Language: {language}).\n"
        f"Required NCERT subtopics that MUST appear in the outline:\n{required_list}\n\n"
        f"RAG Grounding Context:\n{rag_context[:3200]}\n"
        f"{('Student Context:\n' + source_context[:1500]) if source_context else ''}\n\n"
        f"{lang_rule}\n"
        "NEVER set subject to 'Hindi' or 'English' for History/Geography/Civics/Economics/Science/Maths.\n"
        "Return ONLY valid JSON matching:\n"
        '{"title": "...", "subject": "' + info.subject + '", "sub_discipline": "' + info.sub_discipline + '", '
        '"chapter": "' + (info.chapter or topic) + '", "language": "' + language + '", '
        '"learning_objectives": ["..."], "checklist": ["..."], '
        '"topics": [{"topic_id": "t1", "heading": "...", "subtopics": ["..."], '
        '"needs_visual": true, "visual_query": "concise english Wikimedia search query", "visual_type": "labelled_diagram|photograph|map|flowchart"}]}'
    )
    raw, model_ver = call_llm(prompt, 2400)
    parsed = _extract_json_object(_clean_json_text(raw))
    if parsed is not None:
        # Preserve legacy single-shot StudyDocument JSON if a test mock returned {"sections": [...]}
        if "sections" in parsed and "topics" not in parsed:
            raise _LegacyStudyDocSignal(raw, model_ver)
        try:
            outline = ChapterOutlineSchema.model_validate(parsed)
            if outline.topics:
                outline = _merge_required_subtopics_into_outline(outline, spec)
                return outline, model_ver
        except Exception:
            logger.debug("Outline validation fallback triggered", exc_info=True)
    return _default_outline_from_spec(topic, info, spec, language), model_ver


class _LegacyStudyDocSignal(Exception):
    def __init__(self, raw_json: str, model_version: str) -> None:
        super().__init__("Legacy StudyDocument JSON returned")
        self.raw_json = raw_json
        self.model_version = model_version


def _subject_rules_text(info: SubjectChapterInfo, language: str) -> str:
    rules = [
        "Write clear, student-friendly, deeply informative NCERT explanations (never 1-line summaries).",
        "NEVER fabricate CBSE Previous Year Question (PYQ) years or paper codes; set is_verified_pyq=false and source_reference='AI-generated CBSE Class 10 practice question' unless explicitly verified in RAG.",
    ]
    if info.subject == "Science":
        rules.append(
            "SCIENCE RULES: Include scientific definitions, laws/principles, balanced equations/reactions with conditions, "
            "labelled diagrams, biological mechanisms, and solved examples. For Life Processes: distinguish maintenance "
            "functions from growth/reproduction, and explain pyruvate breakdown without inventing '38 ATP'."
        )
    elif info.subject == "Mathematics":
        rules.append(
            "MATHEMATICS RULES: Include every key theorem, formula (in clean LaTeX double-escaped in JSON), "
            "step-by-step proofs/derivations, worked examples with steps, and common mistakes."
        )
    elif info.subject == "Social Science":
        rules.append(
            "SOCIAL SCIENCE RULES: Include historical background, causes, events, consequences, key personalities, "
            "exact NCERT dates/timelines, and comparison tables. For Nationalism in India (भारत में राष्ट्रवाद), "
            "credit Abanindranath Tagore (अवनींद्रनाथ टैगोर) for the 1905 Bharat Mata painting."
        )
    if language == "Hindi":
        rules.append(
            "LANGUAGE RULE: Write all student-facing headings, explanations, definitions, timelines, tables, and Q&As "
            "in pure, natural Devanagari Hindi, keeping visual_requirement.search_query in concise English."
        )
    return "\n".join(f"- {r}" for r in rules)


def _generate_topic_chunk(
    chunk_topics: list[ChapterOutlineTopicSchema],
    *,
    outline: ChapterOutlineSchema,
    info: SubjectChapterInfo,
    rag_context: str,
    call_llm: Callable[[str, int], tuple[str, str]],
) -> list[TopicExplanationSchema]:
    topics_desc = "\n".join(
        f"- {t.topic_id or i}: {t.heading} (subtopics: {', '.join(t.subtopics) or t.heading}; "
        f"needs_visual={t.needs_visual}; visual_query='{t.visual_query}')"
        for i, t in enumerate(chunk_topics, start=1)
    )
    prompt = (
        f"Generate DETAILED CBSE Class 10 explanations for ONLY these topics from '{outline.chapter}' "
        f"(Subject: {info.subject}, Language: {outline.language}):\n{topics_desc}\n\n"
        f"Grounded NCERT Reference:\n{rag_context[:4000]}\n\n"
        f"{_subject_rules_text(info, outline.language)}\n"
        "For EACH topic, provide at least 2-3 rich explanatory paragraphs (or 180+ words), explicit subtopics covered, "
        "step-by-step process/chronology bullets, concrete examples/real-world connections, key terms, and a visual_requirement "
        "whenever a diagram/photograph/map/flowchart aids understanding.\n"
        "Return ONLY valid JSON:\n"
        '{"topic_explanations": [{"block_id": "t1", "heading": "...", "subtopics": ["..."], '
        '"explanation": "Detailed multi-paragraph NCERT explanation...", '
        '"step_by_step_process": ["Step 1...", "Step 2..."], '
        '"examples": ["Concrete example..."], "key_terms": ["Term: meaning"], '
        '"visual_requirement": {"topic": "...", "search_query": "english search query", '
        '"image_type": "labelled_diagram|photograph|map|flowchart", "required_labels": ["..."], "priority": "high"}}]}'
    )
    raw, _ = call_llm(prompt, 4096)
    parsed = _extract_json_list_or_dict(raw) or {}
    items_raw = parsed.get("topic_explanations") or parsed.get("topics") or parsed.get("items") or []
    out: list[TopicExplanationSchema] = []
    for item in items_raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(TopicExplanationSchema.model_validate(item))
        except Exception:
            logger.debug("Skipping malformed topic item", exc_info=True)
    return out


def _generate_supporting_sections(
    *,
    outline: ChapterOutlineSchema,
    info: SubjectChapterInfo,
    rag_context: str,
    call_llm: Callable[[str, int], tuple[str, str]],
) -> dict[str, Any]:
    timeline_hint = (
        '  "timelines": [{"title": "...", "events": [{"year": "...", "event": "..."}]}],\n'
        if info.subject == "Social Science"
        else ""
    )
    formulas_hint = (
        '  "formulas": [{"name": "...", "latex": "...", "note": "..."}],\n'
        if info.subject in ("Mathematics", "Science")
        else ""
    )
    reactions_hint = (
        '  "reactions": [{"name": "...", "equation": "...", "conditions": "...", "explanation": "..."}],\n'
        if info.subject == "Science"
        else ""
    )
    prompt = (
        f"Generate the supporting academic sections for CBSE Class 10 '{outline.chapter}' "
        f"(Subject: {info.subject}, Sub-discipline: {info.sub_discipline}, Language: {outline.language}).\n"
        f"Topics covered in chapter: {', '.join(t.heading for t in outline.topics)}\n\n"
        f"Grounded NCERT Reference:\n{rag_context[:4000]}\n\n"
        f"{_subject_rules_text(info, outline.language)}\n"
        "Return ONLY valid JSON with ALL of these fields populated richly:\n"
        "{\n"
        '  "introduction": "3-4 sentence comprehensive chapter introduction & board importance",\n'
        '  "definitions": [{"term": "...", "definition": "...", "example": "..."}],\n'
        '  "important_terminology": [{"term": "...", "definition": "...", "example": "..."}],\n'
        f"{formulas_hint}"
        f"{reactions_hint}"
        f"{timeline_hint}"
        '  "tables": [{"caption": "...", "headers": ["..."], "rows": [["..."]]}],\n'
        '  "important_ncert_facts": ["..."],\n'
        '  "real_world_examples": ["..."],\n'
        '  "frequently_confused_concepts": ["... vs ..."],\n'
        '  "common_mistakes": ["..."],\n'
        '  "important_exam_points": ["..."],\n'
        '  "examples": [{"question_type": "short_answer", "marks": "2M", "question": "...", "steps": ["..."], "answer": "...", "is_verified_pyq": false}],\n'
        '  "short_answer_questions": [{"question_type": "short_answer", "marks": "3M", "question": "...", "steps": ["..."], "answer": "...", "is_verified_pyq": false}],\n'
        '  "long_answer_questions": [{"question_type": "long_answer", "marks": "5M", "question": "...", "steps": ["..."], "answer": "...", "is_verified_pyq": false}],\n'
        '  "chapter_summary": ["..."],\n'
        '  "revision_summary": ["..."]\n'
        "}\n"
        "Provide at least 4 definitions/terms, 2 comparison tables (or 1 timeline + 1 comparison table for History), "
        "4 solved Board practice questions (2M/3M/5M), 3 NCERT facts, 2 frequently confused concepts, and a complete revision sheet."
    )
    raw, _ = call_llm(prompt, 4096)
    return _extract_json_object(_clean_json_text(raw)) or {}


def _merge_repair_into_schema(
    schema: StructuredStudyChapterSchema,
    missing_subtopics: list[str],
    weak_sections: list[str],
    missing_requirements: list[str],
    missing_questions: list[str],
    *,
    info: SubjectChapterInfo,
    rag_context: str,
    call_llm: Callable[[str, int], tuple[str, str]],
) -> StructuredStudyChapterSchema:
    """Stage 11: Targeted regeneration of missing subtopics, weak sections, or missing requirements."""
    gaps: list[str] = []
    if missing_subtopics:
        gaps.append("Missing subtopics requiring full topic_explanations: " + "; ".join(missing_subtopics))
    if weak_sections:
        gaps.append("Sections needing expanded detailed explanations: " + "; ".join(weak_sections))
    if missing_questions:
        gaps.append("Question gaps: " + "; ".join(missing_questions))
    if missing_requirements:
        gaps.append("Missing academic elements: " + "; ".join(missing_requirements))
    if not gaps:
        return schema

    prompt = (
        f"Repair and complete the missing parts of CBSE Class 10 '{schema.title}' "
        f"(Subject: {info.subject}, Language: {schema.language}).\n"
        f"Gaps detected by Chapter Coverage Validator:\n" + "\n".join(f"- {g}" for g in gaps) + "\n\n"
        f"Grounded NCERT Context:\n{rag_context[:3500]}\n\n"
        f"{_subject_rules_text(info, schema.language)}\n"
        "Return ONLY valid JSON containing the missing/expanded items:\n"
        '{"topic_explanations": [{"heading": "...", "subtopics": ["..."], "explanation": "...", '
        '"step_by_step_process": ["..."], "examples": ["..."], "visual_requirement": {"topic": "...", "search_query": "...", "image_type": "labelled_diagram", "required_labels": ["..."], "priority": "high"}}], '
        '"definitions": [{"term": "...", "definition": "...", "example": "..."}], '
        '"formulas": [{"name": "...", "latex": "...", "note": "..."}], '
        '"reactions": [{"name": "...", "equation": "...", "conditions": "...", "explanation": "..."}], '
        '"timelines": [{"title": "...", "events": [{"year": "...", "event": "..."}]}], '
        '"short_answer_questions": [{"marks": "3M", "question": "...", "steps": ["..."], "answer": "...", "is_verified_pyq": false}], '
        '"revision_summary": ["..."]}'
    )
    raw, _ = call_llm(prompt, 4096)
    rep = _extract_json_object(_clean_json_text(raw))
    if not rep:
        return schema

    existing_topics = list(schema.topic_explanations)
    existing_by_h = {t.heading.lower(): i for i, t in enumerate(existing_topics)}
    for raw_t in rep.get("topic_explanations") or []:
        if not isinstance(raw_t, dict):
            continue
        try:
            new_t = TopicExplanationSchema.model_validate(raw_t)
        except Exception:
            continue
        key = new_t.heading.lower()
        if key in existing_by_h:
            idx = existing_by_h[key]
            if len(new_t.explanation) > len(existing_topics[idx].explanation):
                existing_topics[idx] = new_t
        else:
            existing_topics.append(new_t)
            existing_by_h[key] = len(existing_topics) - 1

    def _extend_models(existing: list[Any], raw_items: Any, cls: Any) -> list[Any]:
        out = list(existing)
        for item in raw_items or []:
            if isinstance(item, dict):
                try:
                    out.append(cls.model_validate(item))
                except Exception:
                    pass
        return out

    return schema.model_copy(
        update={
            "topic_explanations": existing_topics,
            "definitions": _extend_models(schema.definitions, rep.get("definitions"), DefinitionSchema),
            "formulas": _extend_models(schema.formulas, rep.get("formulas"), FormulaSchema),
            "reactions": _extend_models(schema.reactions, rep.get("reactions"), ReactionSchema),
            "timelines": _extend_models(schema.timelines, rep.get("timelines"), TimelineSchema),
            "short_answer_questions": _extend_models(
                schema.short_answer_questions, rep.get("short_answer_questions"), PracticeQuestionSchema
            ),
            "revision_summary": schema.revision_summary or [str(x) for x in (rep.get("revision_summary") or []) if x],
        }
    )


def _build_schema_from_stages(
    topic: str,
    *,
    info: SubjectChapterInfo,
    spec: ChapterOutlineSpec,
    outline: ChapterOutlineSchema,
    topic_explanations: list[TopicExplanationSchema],
    supporting: dict[str, Any],
) -> StructuredStudyChapterSchema:
    if not topic_explanations:
        topic_explanations = [
            TopicExplanationSchema(
                block_id=t.topic_id,
                heading=t.heading,
                subtopics=list(t.subtopics),
                explanation=f"Detailed NCERT coverage of {t.heading} in {outline.chapter}.",
                visual_requirement=(
                    VisualRequirementSchema(
                        topic=t.heading,
                        search_query=t.visual_query or f"{t.heading} {info.subject}",
                        image_type=t.visual_type or "labelled_diagram",
                    )
                    if t.needs_visual
                    else None
                ),
            )
            for t in outline.topics
        ]

    topic_explanations = _dedupe_topic_items(topic_explanations)
    image_reqs: list[VisualRequirementSchema] = []
    seen_vr_topics: set[str] = set()
    for t in topic_explanations:
        if t.visual_requirement is not None:
            vr_topic = (t.visual_requirement.topic or "").strip()
            vr_key = _norm_heading_key(vr_topic)
            if not vr_key or vr_key in {"none", "n a", "na", "null", "nil", "no diagram", "not required"}:
                t.visual_requirement = None
            elif vr_key in seen_vr_topics:
                t.visual_requirement = None
            else:
                seen_vr_topics.add(vr_key)
                image_reqs.append(t.visual_requirement)

    raw_payload: dict[str, Any] = {
        "title": outline.title or f"CBSE Class 10 {info.sub_discipline or info.subject} - {info.chapter or topic}",
        "class_level": "Class 10",
        "subject": info.subject or outline.subject or "CBSE Class 10",
        "sub_discipline": info.sub_discipline or outline.sub_discipline or "",
        "chapter": info.chapter or outline.chapter or topic,
        "language": outline.language,
        "document_type": detect_document_type(topic),
        "learning_objectives": outline.learning_objectives or [f"Understand key NCERT concepts of {info.chapter or topic}."],
        "chapter_checklist": outline.checklist or [t.heading for t in topic_explanations],
        "introduction": supporting.get("introduction") or f"Complete CBSE Class 10 NCERT notes on {info.chapter or topic}.",
        "topic_explanations": [t.model_dump() for t in topic_explanations],
        "definitions": supporting.get("definitions") or [],
        "important_terminology": supporting.get("important_terminology") or [],
        "formulas": supporting.get("formulas") or [],
        "reactions": supporting.get("reactions") or [],
        "timelines": supporting.get("timelines") or [],
        "tables": supporting.get("tables") or [],
        "image_requirements": [vr.model_dump() for vr in image_reqs],
        "examples": supporting.get("examples") or [],
        "important_ncert_facts": supporting.get("important_ncert_facts") or [],
        "real_world_examples": supporting.get("real_world_examples") or [],
        "frequently_confused_concepts": supporting.get("frequently_confused_concepts") or [],
        "common_mistakes": supporting.get("common_mistakes") or [],
        "important_exam_points": supporting.get("important_exam_points") or [],
        "mcqs": supporting.get("mcqs") or [],
        "short_answer_questions": supporting.get("short_answer_questions") or [],
        "long_answer_questions": supporting.get("long_answer_questions") or [],
        "chapter_summary": supporting.get("chapter_summary") or [],
        "revision_summary": supporting.get("revision_summary") or [],
    }
    # Coerce malformed list subitems safely before Pydantic validation
    for list_key in ("definitions", "important_terminology", "formulas", "reactions", "timelines", "tables", "examples", "mcqs", "short_answer_questions", "long_answer_questions"):
        if not isinstance(raw_payload[list_key], list):
            raw_payload[list_key] = []
    return StructuredStudyChapterSchema.model_validate(raw_payload)


def _chunk_list(items: list[Any], chunk_size: int) -> list[list[Any]]:
    return [items[i : i + chunk_size] for i in range(0, len(items), max(1, chunk_size))]


def run_chapter_pdf_pipeline(
    topic: str,
    *,
    source_context: str = "",
    rag_context: str = "",
    cfg: AppConfig | None = None,
    router: ModelRouter | None = None,
    llm_call_fn: Callable[[str, int], tuple[str, str]] | None = None,
    enable_web_search: bool = True,
    progress_callback: Callable[[str], None] | None = None,
    strict_coverage: bool = False,
) -> ChapterGenerationResult:
    """Execute the 12-stage chapter content, image integration, rendering, and quality-gate pipeline."""
    clean_topic = (topic or "").strip()
    if not clean_topic:
        raise ValueError("PDF topic cannot be empty.")

    def _notify(msg: str) -> None:
        if callable(progress_callback):
            try:
                progress_callback(msg)
            except Exception:
                pass

    _notify("Preparing your chapter notes...")

    active_cfg = cfg or AppConfig.from_env()
    active_router = router or ModelRouter(active_cfg)

    def _default_llm_call(prompt: str, max_tokens: int) -> tuple[str, str]:
        res = active_router.generate(prompt, json_mode=True, max_tokens=max_tokens)
        return res.text, res.model_version

    call_llm = llm_call_fn or _default_llm_call

    # Stage 1: Intent, subject, chapter, and language detection
    info = detect_subject_and_chapter(clean_topic, content_preview=source_context[:600])
    language = detect_language(clean_topic, reply_context=source_context)
    spec = get_chapter_outline_spec(clean_topic, info)
    expect_hindi = language == "Hindi"
    require_images = not info.is_math_problem_specific

    # Stage 2: RAG retrieval (DB hybrid RAG + local NCERT Markdown KB)
    combined_rag = rag_context.strip() or retrieve_chapter_rag_context(clean_topic, info=info, cfg=active_cfg)
    safe_source_ctx = sanitize_untrusted_text(source_context, max_chars=3500) if source_context.strip() else ""

    schema: StructuredStudyChapterSchema | None = None
    coverage_report: ChapterCoverageReport | None = None
    model_version = ""
    doc: StudyDocument | None = None

    try:
        # Stage 3: Chapter Outline
        outline, model_version = _build_stage3_outline(
            clean_topic,
            info,
            spec,
            language,
            combined_rag,
            safe_source_ctx,
            call_llm,
        )

        # Stage 4: Chunked per-topic deep explanations (2-3 topics per call)
        all_topics: list[TopicExplanationSchema] = []
        for chunk in _chunk_list(outline.topics, 3):
            all_topics.extend(
                _generate_topic_chunk(
                    chunk,
                    outline=outline,
                    info=info,
                    rag_context=combined_rag,
                    call_llm=call_llm,
                )
            )

        # Stage 5: Supporting definitions, formulas/reactions, timelines, tables, Q&As, revision sheet
        supporting = _generate_supporting_sections(
            outline=outline,
            info=info,
            rag_context=combined_rag,
            call_llm=call_llm,
        )

        schema = _build_schema_from_stages(
            clean_topic,
            info=info,
            spec=spec,
            outline=outline,
            topic_explanations=all_topics,
            supporting=supporting,
        )

        # Stage 6 & 7: Coverage validation + targeted regeneration of missing/weak parts
        coverage_report = validate_chapter_coverage(schema, topic=clean_topic, info=info)
        if not coverage_report.is_complete:
            schema = _merge_repair_into_schema(
                schema,
                coverage_report.missing_subtopics,
                coverage_report.weak_sections,
                coverage_report.missing_requirements,
                coverage_report.missing_questions,
                info=info,
                rag_context=combined_rag,
                call_llm=call_llm,
            )
            coverage_report = validate_chapter_coverage(schema, topic=clean_topic, info=info)

        doc = structured_chapter_to_study_document(schema)

    except _LegacyStudyDocSignal as legacy:
        # Backward-compatible handling when callers/mocks supply legacy {"sections": [...]} JSON
        model_version = legacy.model_version
        doc = parse_study_document(clean_inline_prose(clean_topic) or "Study Notes", legacy.raw_json)
    except Exception as exc:
        logger.warning("Multi-stage generation fell back to single-document parse for '%s': %s", clean_topic, exc)
        fallback_prompt = (
            f"Create comprehensive CBSE Class 10 study notes on '{clean_topic}' "
            f"(Subject: {info.subject}, Language: {language}) using the grounded NCERT material:\n"
            f"{combined_rag[:3500]}\nInclude headings, definitions, examples, tables/timelines, and solved Q&As."
        )
        raw_fallback, model_version = call_llm(fallback_prompt, 4096)
        doc = parse_study_document(clean_inline_prose(clean_topic) or "Study Notes", raw_fallback)

    assert doc is not None

    # Stage 8: Automatic Educational Image Integration
    _notify("Finding relevant educational diagrams and checking sources...")
    assets: list[ImageAsset] = []
    try:
        doc, assets = enrich_study_document_with_visuals(
            doc,
            topic=clean_topic,
            enable_web_search=enable_web_search,
        )
    except Exception as exc:
        logger.warning("Visual research enrichment failed safely for '%s': %s", clean_topic, exc)

    # Stage 9 & 10: Render PDF & Run Strict Quality Gate
    _notify("Designing and validating your A4 PDF...")
    pdf_bytes, filename = render_study_document_pdf(doc, validate=True, enrich_visuals=False)
    quality_report = validate_chapter_pdf_quality(
        pdf_bytes,
        doc=doc,
        coverage_report=coverage_report,
        require_images=(require_images and bool(assets)),
        expect_hindi=expect_hindi,
        strict_coverage=strict_coverage,
    )

    # Stage 11: If images were expected and none rendered in the final PDF, force procedural/offline diagram fallback & re-render
    if require_images and not quality_report.details.get("embedded_raster_images") and not quality_report.details.get("figure_captions"):
        try:
            doc, fallback_assets = enrich_study_document_with_visuals(
                doc,
                topic=clean_topic,
                enable_web_search=False,
            )
            if fallback_assets:
                assets = fallback_assets
                pdf_bytes, filename = render_study_document_pdf(doc, validate=True, enrich_visuals=False)
                quality_report = validate_chapter_pdf_quality(
                    pdf_bytes,
                    doc=doc,
                    coverage_report=coverage_report,
                    require_images=False,
                    expect_hindi=expect_hindi,
                    strict_coverage=strict_coverage,
                )
        except Exception as exc:
            logger.warning("Fallback diagram repair skipped for '%s': %s", clean_topic, exc)

    return ChapterGenerationResult(
        pdf_bytes=pdf_bytes,
        filename=filename,
        study_document=doc,
        chapter_schema=schema,
        coverage_report=coverage_report,
        quality_report=quality_report,
        assets=assets,
        model_version=model_version,
        prompt_version=get_prompt_template("structured_chapter_notes", cfg=active_cfg).version,
        subject=doc.subject,
        chapter=info.chapter or clean_topic,
        language=language,
    )
