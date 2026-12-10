"""Controlled offline ML training pipeline with train/val/test split and approval gates."""

from __future__ import annotations

from dataclasses import dataclass

from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

from ml_engine.classifier import SubjectRouterClassifier
from ml_engine.dataset_manager import BenchmarkItem, load_benchmark_dataset
from ml_engine.model_registry import ModelArtifactRecord, ModelRegistry


@dataclass(frozen=True)
class TrainingOutcome:
    version: str
    baseline_accuracy: float
    validation_accuracy: float
    test_accuracy: float
    promoted: bool
    record: ModelArtifactRecord


def train_subject_classifier_offline(
    *,
    version: str,
    dataset: list[BenchmarkItem] | None = None,
    approved_by_human: bool = False,
    registry: ModelRegistry | None = None,
) -> TrainingOutcome:
    """Train a subject classifier with strict train/val/test split and baseline gating."""
    items = dataset or load_benchmark_dataset()
    texts = [it.question for it in items]
    labels = [it.subject for it in items]

    X_train, X_temp, y_train, y_temp = train_test_split(
        texts, labels, test_size=0.3, random_state=42, stratify=labels
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_temp, y_temp, test_size=0.5, random_state=42, stratify=y_temp
    )

    # Rule-only baseline accuracy on test split
    baseline_clf = SubjectRouterClassifier(pipeline=None)
    baseline_preds = [baseline_clf.predict(t).subject for t in X_test]
    baseline_acc = float(accuracy_score(y_test, baseline_preds))

    trained_clf = SubjectRouterClassifier.fit_from_samples(zip(X_train, y_train))
    val_preds = [trained_clf.predict(t).subject for t in X_val]
    test_preds = [trained_clf.predict(t).subject for t in X_test]
    val_acc = float(accuracy_score(y_val, val_preds))
    test_acc = float(accuracy_score(y_test, test_preds))

    reg = registry or ModelRegistry()
    rec = reg.register_model(
        model_name="subject_router",
        version=version,
        model_obj=trained_clf,
        baseline_score=baseline_acc,
        eval_score=test_acc,
        approved_by_human=approved_by_human,
        metadata={"val_accuracy": round(val_acc, 4), "train_size": len(X_train)},
    )
    return TrainingOutcome(
        version=version,
        baseline_accuracy=round(baseline_acc, 4),
        validation_accuracy=round(val_acc, 4),
        test_accuracy=round(test_acc, 4),
        promoted=rec.is_active,
        record=rec,
    )
