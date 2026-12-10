"""Lightweight deterministic and lexical feature extraction for Class 10 ML tasks."""

from __future__ import annotations

from dataclasses import dataclass
import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_MATH_SYMBOL_RE = re.compile(r"[=+\-*/^√²³πθ∠△∥⊥∑]|\\frac|\\sqrt|\\sin|\\cos|\\tan")
_MARKS_RE = re.compile(r"\b([1-5])\s*(?:m|mark|marks)\b", re.IGNORECASE)


@dataclass(frozen=True)
class QuestionFeatures:
    char_len: int
    word_count: int
    devanagari_ratio: float
    has_math_symbols: bool
    explicit_marks: int | None
    has_proof_cue: bool
    has_mcq_cue: bool


def extract_question_features(text: str) -> QuestionFeatures:
    clean = (text or "").strip()
    n_chars = max(1, len(clean))
    deva_count = len(_DEVANAGARI_RE.findall(clean))
    marks_m = _MARKS_RE.search(clean)
    low = clean.lower()
    return QuestionFeatures(
        char_len=len(clean),
        word_count=len(clean.split()),
        devanagari_ratio=round(deva_count / n_chars, 4),
        has_math_symbols=bool(_MATH_SYMBOL_RE.search(clean)),
        explicit_marks=int(marks_m.group(1)) if marks_m else None,
        has_proof_cue=any(k in low for k in ("prove that", "show that", "derive", "justify", "explain why")),
        has_mcq_cue=any(k in low for k in ("mcq", "choose the correct", "(a)", "option")),
    )
