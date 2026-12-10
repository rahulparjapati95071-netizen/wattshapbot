"""Hybrid rule + scikit-learn TF-IDF subject & chapter classifier with confidence fallback."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from image_research.chapter_detector import detect_subject_and_chapter
from ml_engine.feature_extraction import extract_question_features


@dataclass(frozen=True)
class SubjectPrediction:
    subject: str
    chapter: str
    confidence: float
    source: str  # "hybrid_ml" | "rule_engine" | "ambiguous_llm_fallback"
    needs_llm_fallback: bool = False


class SubjectRouterClassifier:
    """Lightweight scikit-learn classifier paired with deterministic CBSE Class 10 rules."""

    def __init__(self, pipeline: Pipeline | None = None) -> None:
        self.pipeline = pipeline

    @classmethod
    def fit_from_samples(cls, samples: Iterable[tuple[str, str]]) -> "SubjectRouterClassifier":
        texts: list[str] = []
        labels: list[str] = []
        for text, subj in samples:
            if text and subj:
                texts.append(text)
                labels.append(subj)
        pipe = Pipeline(
            [
                ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, max_features=6000)),
                ("clf", LogisticRegression(max_iter=500, random_state=42)),
            ]
        )
        pipe.fit(texts, labels)
        return cls(pipeline=pipe)

    def predict(self, text: str) -> SubjectPrediction:
        feats = extract_question_features(text)
        chap_info = detect_subject_and_chapter(text, content_preview=text)
        if feats.devanagari_ratio >= 0.25 and chap_info.subject in {"Hindi", "CBSE Class 10"}:
            return SubjectPrediction(
                subject="Hindi",
                chapter=chap_info.chapter,
                confidence=0.92,
                source="rule_engine",
                needs_llm_fallback=False,
            )

        if self.pipeline is not None:
            probs = self.pipeline.predict_proba([text])[0]
            classes = list(self.pipeline.classes_)
            best_idx = int(probs.argmax())
            ml_subj = str(classes[best_idx])
            ml_conf = float(probs[best_idx])
            if chap_info.subject and chap_info.subject != "CBSE Class 10" and chap_info.subject == ml_subj:
                conf = min(0.99, round(max(ml_conf, 0.85), 4))
                return SubjectPrediction(ml_subj, chap_info.chapter, conf, "hybrid_ml", False)
            if ml_conf >= 0.45:
                return SubjectPrediction(ml_subj, chap_info.chapter, round(ml_conf, 4), "hybrid_ml", False)

        if chap_info.subject and chap_info.subject != "CBSE Class 10":
            return SubjectPrediction(chap_info.subject, chap_info.chapter, 0.78, "rule_engine", False)

        return SubjectPrediction(
            subject="CBSE Class 10",
            chapter=chap_info.chapter,
            confidence=0.35,
            source="ambiguous_llm_fallback",
            needs_llm_fallback=True,
        )
