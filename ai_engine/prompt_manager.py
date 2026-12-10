"""Versioned prompt management with database override and anti-fabrication guardrails."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from sqlalchemy import select

from config import AppConfig
from database.models import PromptVersion
from database.session import get_db_session

logger = logging.getLogger("study_coach_bot.prompts")


@dataclass(frozen=True)
class PromptSpec:
    name: str
    version: str
    template: str


BUILTIN_PROMPTS: dict[str, PromptSpec] = {
    "structured_chapter_notes": PromptSpec(
        name="structured_chapter_notes",
        version="v2.1-cbse10",
        template=(
            "You are CBSE Class 10 AI Study Coach (2026-27 NCERT syllabus).\n"
            "Create a complete, student-friendly, strictly NCERT-aligned study chapter JSON for: '{topic}' "
            "(Subject: {subject}, Language: {language}).\n"
            "{context_block}\n"
            "CRITICAL ACADEMIC INTEGRITY RULES:\n"
            "1. NEVER fabricate CBSE Previous Year Question (PYQ) years or paper codes. "
            "Set `is_verified_pyq: false` and `source_reference: 'AI-generated CBSE Class 10 practice question'` "
            "unless an exact verified CBSE PYQ appears in the provided trusted RAG context.\n"
            "2. Identify every major concept that genuinely benefits from a diagram/illustration in `image_requirements` "
            "(with `topic`, `search_query`, `image_type`, `placement`, `required_labels`, `priority`) AND inside each "
            "matching `topic_explanations[i].visual_requirement`.\n"
            "3. For Class 10 Science Life Processes: distinguish maintenance processes from growth/reproduction, "
            "and describe aerobic vs anaerobic respiration via the 3-carbon pyruvate pathway (never invent '38 ATP').\n"
            "4. Return ONLY valid JSON matching the schema (no markdown fences)."
        ),
    ),
    "rag_grounded_answer": PromptSpec(
        name="rag_grounded_answer",
        version="v2.0-rag",
        template=(
            "You are CBSE Class 10 AI Study Coach.\n"
            "Answer the student's question using ONLY the trusted NCERT/CBSE context below when available.\n"
            "If the provided sources do not establish the answer, state clearly what is missing instead of guessing.\n"
            "Cite source titles and page/chapter references accurately.\n"
            "Never fabricate CBSE PYQ years or marking schemes.\n\n"
            "Trusted Context:\n{context}\n\nStudent Question: {question}"
        ),
    ),
}


def get_prompt_template(prompt_name: str, cfg: AppConfig | None = None) -> PromptSpec:
    """Load active prompt template from DB PromptVersion table or fall back to built-in version."""
    active_cfg = cfg or AppConfig.from_env()
    if active_cfg.database_configured:
        try:
            with get_db_session(active_cfg.database_url) as session:
                row = session.scalar(
                    select(PromptVersion)
                    .where(PromptVersion.prompt_name == prompt_name, PromptVersion.is_active.is_(True))
                    .order_by(PromptVersion.created_at.desc())
                )
                if row is not None:
                    return PromptSpec(name=row.prompt_name, version=row.version, template=row.template_text)
        except Exception:
            logger.debug("Falling back to built-in prompt '%s'", prompt_name, exc_info=True)
    if prompt_name not in BUILTIN_PROMPTS:
        raise KeyError(f"Unknown prompt template: {prompt_name}")
    return BUILTIN_PROMPTS[prompt_name]
