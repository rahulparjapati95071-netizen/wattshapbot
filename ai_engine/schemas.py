"""Pydantic v2 schemas for structured CBSE Class 10 study notes and visual requirements."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator, model_validator

_IMAGE_TYPE_MAP = {
    "labelled_diagram": "labelled_diagram",
    "labeled_diagram": "labelled_diagram",
    "scientific_diagram": "labelled_diagram",
    "biology_diagram": "labelled_diagram",
    "diagram": "labelled_diagram",
    "concept_diagram": "concept_diagram",
    "concept_map": "concept_diagram",
    "mind_map": "concept_diagram",
    "concept_illustration": "concept_illustration",
    "illustration": "concept_illustration",
    "photograph": "photograph",
    "photo": "photograph",
    "map": "map",
    "graph": "graph",
    "flowchart": "flowchart",
    "chart": "chart",
}


class VisualRequirementSchema(BaseModel):
    """Single educational visual requirement extracted alongside chapter content."""

    requirement_id: str = Field(default="")
    topic: str = Field(min_length=2)
    search_query: str = Field(min_length=2)
    image_type: Literal[
        "labelled_diagram",
        "concept_diagram",
        "concept_illustration",
        "photograph",
        "map",
        "graph",
        "flowchart",
        "chart",
    ] = "labelled_diagram"
    placement: str = Field(default="after_topic_explanation")
    target_section_heading: str = Field(default="")
    required_labels: list[str] = Field(default_factory=list)
    priority: Literal["high", "medium", "low"] = "high"

    @field_validator("image_type", mode="before")
    @classmethod
    def _normalize_image_type(cls, value: Any) -> str:
        raw = str(value or "labelled_diagram").strip().lower().replace("-", "_").replace(" ", "_")
        return _IMAGE_TYPE_MAP.get(raw, "labelled_diagram")

    @field_validator("priority", mode="before")
    @classmethod
    def _normalize_priority(cls, value: Any) -> str:
        raw = str(value or "high").strip().lower()
        return raw if raw in {"high", "medium", "low"} else "high"


class TopicExplanationSchema(BaseModel):
    block_id: str = Field(default="")
    heading: str
    explanation: str
    subtopics: list[str] = Field(default_factory=list)
    step_by_step_process: list[str] = Field(default_factory=list)
    examples: list[str] = Field(default_factory=list)
    key_terms: list[str] = Field(default_factory=list)
    visual_requirement: VisualRequirementSchema | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("heading"):
            out["heading"] = out.get("title") or out.get("topic") or "Key Concept"
        if not out.get("explanation"):
            out["explanation"] = (
                out.get("content") or out.get("summary") or out.get("description") or out.get("text") or ""
            )
        return out


class DefinitionSchema(BaseModel):
    term: str
    definition: str
    example: str = ""


class FormulaSchema(BaseModel):
    name: str
    latex: str
    note: str = ""


class ReactionSchema(BaseModel):
    name: str
    equation: str
    conditions: str = ""
    explanation: str = ""


class TableSchema(BaseModel):
    caption: str = ""
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)


class TimelineEventSchema(BaseModel):
    year: str
    event: str


class TimelineSchema(BaseModel):
    title: str = "Key Dates & Timeline"
    events: list[TimelineEventSchema] = Field(default_factory=list)


class ChapterOutlineTopicSchema(BaseModel):
    topic_id: str = ""
    heading: str
    subtopics: list[str] = Field(default_factory=list)
    needs_visual: bool = False
    visual_query: str = ""
    visual_type: str = "labelled_diagram"


class ChapterOutlineSchema(BaseModel):
    title: str
    subject: str = "CBSE Class 10"
    sub_discipline: str = ""
    chapter: str = ""
    language: str = "English"
    learning_objectives: list[str] = Field(default_factory=list)
    checklist: list[str] = Field(default_factory=list)
    topics: list[ChapterOutlineTopicSchema] = Field(default_factory=list)


class ChapterCoverageReport(BaseModel):
    is_complete: bool
    coverage_score: float = 0.0
    chapter: str = ""
    subject: str = ""
    matched_subtopics: list[str] = Field(default_factory=list)
    missing_subtopics: list[str] = Field(default_factory=list)
    weak_sections: list[str] = Field(default_factory=list)
    missing_diagrams: list[str] = Field(default_factory=list)
    missing_questions: list[str] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class PracticeQuestionSchema(BaseModel):
    question_type: Literal["mcq", "short_answer", "long_answer"] = "short_answer"
    marks: str = "3M"
    question: str
    options: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    answer: str
    explanation: str = ""
    is_verified_pyq: bool = False
    source_reference: str = "AI-generated CBSE Class 10 practice question"


class StructuredStudyChapterSchema(BaseModel):
    """Complete validated JSON schema for CBSE Class 10 chapter study notes."""

    title: str
    class_level: str = "Class 10"
    subject: str = "Science"
    sub_discipline: str = ""
    chapter: str = ""
    language: str = "English"
    document_type: str = "Study Notes"
    learning_objectives: list[str] = Field(default_factory=list)
    chapter_checklist: list[str] = Field(default_factory=list)
    introduction: str = ""
    topic_explanations: list[TopicExplanationSchema] = Field(default_factory=list)
    definitions: list[DefinitionSchema] = Field(default_factory=list)
    important_terminology: list[DefinitionSchema] = Field(default_factory=list)
    formulas: list[FormulaSchema] = Field(default_factory=list)
    reactions: list[ReactionSchema] = Field(default_factory=list)
    tables: list[TableSchema] = Field(default_factory=list)
    timelines: list[TimelineSchema] = Field(default_factory=list)
    image_requirements: list[VisualRequirementSchema] = Field(default_factory=list)
    examples: list[PracticeQuestionSchema] = Field(default_factory=list)
    important_ncert_facts: list[str] = Field(default_factory=list)
    real_world_examples: list[str] = Field(default_factory=list)
    frequently_confused_concepts: list[str] = Field(default_factory=list)
    common_mistakes: list[str] = Field(default_factory=list)
    important_exam_points: list[str] = Field(default_factory=list)
    mcqs: list[PracticeQuestionSchema] = Field(default_factory=list)
    short_answer_questions: list[PracticeQuestionSchema] = Field(default_factory=list)
    long_answer_questions: list[PracticeQuestionSchema] = Field(default_factory=list)
    chapter_summary: list[str] = Field(default_factory=list)
    revision_summary: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _coerce_top_level(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("title"):
            subj = out.get("subject") or "CBSE Class 10"
            chap = out.get("chapter") or out.get("topic") or "Study Notes"
            out["title"] = f"CBSE Class 10 {subj} - {chap}"
        return out
