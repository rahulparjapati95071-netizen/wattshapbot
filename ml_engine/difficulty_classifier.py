"""Question difficulty classifier (Basic, Intermediate, Advanced, CBSE Examination Level)."""

from __future__ import annotations

from dataclasses import dataclass

from ml_engine.feature_extraction import extract_question_features


@dataclass(frozen=True)
class DifficultyPrediction:
    level: str  # "Basic" | "Intermediate" | "Advanced" | "CBSE Examination Level"
    confidence: float


def classify_question_difficulty(text: str) -> DifficultyPrediction:
    feats = extract_question_features(text)
    low = (text or "").lower()

    if any(k in low for k in ("case study", "case-based", "assertion", "reason", "board", "5 mark", "5m")):
        return DifficultyPrediction("CBSE Examination Level", 0.88)
    if feats.explicit_marks is not None:
        if feats.explicit_marks >= 4:
            return DifficultyPrediction("CBSE Examination Level", 0.85)
        if feats.explicit_marks == 3 or feats.has_proof_cue:
            return DifficultyPrediction("Intermediate", 0.80)
        if feats.explicit_marks <= 2:
            return DifficultyPrediction("Basic", 0.78)
    if feats.has_proof_cue or ("calculate" in low and "hence" in low):
        return DifficultyPrediction("Advanced", 0.76)
    if feats.word_count <= 10 or any(k in low for k in ("define", "what is", "name the", "state")):
        return DifficultyPrediction("Basic", 0.80)
    return DifficultyPrediction("Intermediate", 0.72)
