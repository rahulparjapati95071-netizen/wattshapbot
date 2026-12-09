"""Educational web image research, validation, planning, and caching for CBSE Class 10 PDFs."""

from image_research.chapter_detector import detect_subject_and_chapter
from image_research.pipeline import enrich_study_document_with_visuals
from image_research.types import ImageAsset, SubjectChapterInfo, VisualPlanItem
from image_research.visual_planner import build_visual_content_plan

__all__ = [
    "ImageAsset",
    "SubjectChapterInfo",
    "VisualPlanItem",
    "build_visual_content_plan",
    "detect_subject_and_chapter",
    "enrich_study_document_with_visuals",
]
