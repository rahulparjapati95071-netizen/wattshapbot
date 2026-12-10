"""Continuous benchmark evaluation framework storing ModelEvaluation metrics in PostgreSQL."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import time

from config import AppConfig
from database.models import ModelEvaluation
from database.session import get_db_session
from ml_engine.classifier import SubjectRouterClassifier
from ml_engine.dataset_manager import BenchmarkItem, load_benchmark_dataset

logger = logging.getLogger("study_coach_bot.evaluation")


@dataclass(frozen=True)
class BenchmarkReport:
    dataset_version: str
    total_questions: int
    subject_accuracy: float
    chapter_hit_rate: float
    avg_latency_ms: float
    retrieval_score: float | None = None
    pdf_quality_score: float | None = None


def run_benchmark_evaluation(
    *,
    classifier: SubjectRouterClassifier | None = None,
    model_name: str = "subject_router",
    model_version: str = "v1-baseline",
    dataset: list[BenchmarkItem] | None = None,
    persist_to_db: bool = True,
    cfg: AppConfig | None = None,
) -> BenchmarkReport:
    items = dataset or load_benchmark_dataset()
    clf = classifier or SubjectRouterClassifier()

    started = time.monotonic()
    subj_hits = 0
    chap_hits = 0
    for item in items:
        pred = clf.predict(item.question)
        if pred.subject.lower() == item.subject.lower():
            subj_hits += 1
        if pred.chapter and (item.chapter.lower() in pred.chapter.lower() or pred.chapter.lower() in item.chapter.lower()):
            chap_hits += 1

    elapsed_ms = (time.monotonic() - started) * 1000.0
    n = max(1, len(items))
    subj_acc = round(subj_hits / n, 4)
    chap_rate = round(chap_hits / n, 4)
    avg_lat = round(elapsed_ms / n, 3)

    report = BenchmarkReport(
        dataset_version="cbse10-v1",
        total_questions=len(items),
        subject_accuracy=subj_acc,
        chapter_hit_rate=chap_rate,
        avg_latency_ms=avg_lat,
    )

    active_cfg = cfg or AppConfig.from_env()
    if persist_to_db and active_cfg.database_configured:
        try:
            with get_db_session(active_cfg.database_url) as session:
                session.add(
                    ModelEvaluation(
                        model_name=model_name,
                        model_version=model_version,
                        evaluation_type="benchmark_classification",
                        dataset_version=report.dataset_version,
                        accuracy_score=report.subject_accuracy,
                        retrieval_score=report.retrieval_score,
                        pdf_quality_score=report.pdf_quality_score,
                        evaluation_metadata={
                            "total_questions": report.total_questions,
                            "chapter_hit_rate": report.chapter_hit_rate,
                            "avg_latency_ms": report.avg_latency_ms,
                        },
                    )
                )
        except Exception:
            logger.debug("Could not persist ModelEvaluation to DB.", exc_info=True)

    return report
