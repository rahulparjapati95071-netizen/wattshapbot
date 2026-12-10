"""Machine Learning, dataset curation, controlled training, and continuous evaluation engine."""

from __future__ import annotations

from ml_engine.classifier import SubjectPrediction, SubjectRouterClassifier
from ml_engine.dataset_manager import BenchmarkItem, build_default_benchmark_dataset, load_benchmark_dataset
from ml_engine.difficulty_classifier import DifficultyPrediction, classify_question_difficulty
from ml_engine.evaluation import BenchmarkReport, run_benchmark_evaluation
from ml_engine.feedback_processor import FeedbackSummary, summarize_verified_feedback
from ml_engine.model_registry import ModelArtifactRecord, ModelRegistry
from ml_engine.training_pipeline import TrainingOutcome, train_subject_classifier_offline

__all__ = [
    "BenchmarkItem",
    "BenchmarkReport",
    "DifficultyPrediction",
    "FeedbackSummary",
    "ModelArtifactRecord",
    "ModelRegistry",
    "SubjectPrediction",
    "SubjectRouterClassifier",
    "TrainingOutcome",
    "build_default_benchmark_dataset",
    "classify_question_difficulty",
    "load_benchmark_dataset",
    "run_benchmark_evaluation",
    "summarize_verified_feedback",
    "train_subject_classifier_offline",
]
