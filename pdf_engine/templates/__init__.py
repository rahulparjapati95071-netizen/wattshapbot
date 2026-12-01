"""Subject template registry for extensible CBSE Class 10 PDF rendering."""

from __future__ import annotations

from pdf_engine.templates.base import SubjectTemplate
from pdf_engine.templates.english import EnglishTemplate
from pdf_engine.templates.generic import GenericSubjectTemplate
from pdf_engine.templates.hindi import HindiTemplate
from pdf_engine.templates.mathematics import MathematicsTemplate
from pdf_engine.templates.science import ScienceTemplate
from pdf_engine.templates.sst import SSTTemplate

_TEMPLATE_REGISTRY: dict[str, type[SubjectTemplate]] = {
    "mathematics": MathematicsTemplate,
    "maths": MathematicsTemplate,
    "math": MathematicsTemplate,
    "science": ScienceTemplate,
    "social science": SSTTemplate,
    "sst": SSTTemplate,
    "english": EnglishTemplate,
    "hindi": HindiTemplate,
}


def get_subject_template(subject: str) -> SubjectTemplate:
    """Return the dedicated template for a subject, or GenericSubjectTemplate for extensible subjects."""
    key = (subject or "").strip().lower()
    cls = _TEMPLATE_REGISTRY.get(key)
    if cls is not None:
        return cls()
    return GenericSubjectTemplate(subject_name=subject or "CBSE Class 10")
