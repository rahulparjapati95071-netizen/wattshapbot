"""Phase 6 tests: 250-question benchmark dataset, ML training gate, rollback, difficulty, and feedback."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from database.models import ModelEvaluation, StudentFeedback
from database.repository import get_or_create_telegram_user, record_student_feedback
from database.session import get_db_session, init_database, reset_engine
from ml_engine.dataset_manager import load_benchmark_dataset
from ml_engine.difficulty_classifier import classify_question_difficulty
from ml_engine.evaluation import run_benchmark_evaluation
from ml_engine.feedback_processor import summarize_verified_feedback
from ml_engine.model_registry import ModelRegistry
from ml_engine.training_pipeline import train_subject_classifier_offline


def test_benchmark_dataset_250_questions_and_difficulty(tmp_path: Path):
    items = load_benchmark_dataset(tmp_path / "bench.json")
    assert len(items) == 250
    subjects = {i.subject for i in items}
    assert subjects == {"Mathematics", "Science", "Social Science", "English", "Hindi"}

    assert classify_question_difficulty("Define Ohm's law.").level == "Basic"
    assert classify_question_difficulty("Prove that tangents from external point are equal 5 marks").level == "CBSE Examination Level"


def test_controlled_training_gating_rollback_feedback_and_eval_db(tmp_path: Path, monkeypatch):
    db_url = f"sqlite:///{(tmp_path / 'ml.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    reset_engine()
    init_database(db_url)

    items = load_benchmark_dataset(tmp_path / "bench.json")
    reg = ModelRegistry(tmp_path / "registry")

    # Without human approval, new model is registered but NOT promoted automatically
    out_unapproved = train_subject_classifier_offline(
        version="v1.0",
        dataset=items,
        approved_by_human=False,
        registry=reg,
    )
    assert out_unapproved.test_accuracy > out_unapproved.baseline_accuracy
    assert out_unapproved.promoted is False
    assert reg.get_active_version("subject_router") is None

    # With human approval and beating baseline, promotion succeeds
    out_approved = train_subject_classifier_offline(
        version="v1.1",
        dataset=items,
        approved_by_human=True,
        registry=reg,
    )
    assert out_approved.promoted is True
    assert reg.get_active_version("subject_router") == "v1.1"

    # Rollback works cleanly
    assert reg.rollback_model(model_name="subject_router", target_version="v1.0") is True
    assert reg.get_active_version("subject_router") == "v1.0"

    # Evaluate and persist ModelEvaluation to DB
    active_clf = reg.load_active_model("subject_router")
    report = run_benchmark_evaluation(
        classifier=active_clf,
        model_version="v1.0",
        dataset=items,
        persist_to_db=True,
    )
    assert report.subject_accuracy >= 0.90

    with get_db_session(db_url) as session:
        evals = list(session.scalars(select(ModelEvaluation)))
        assert len(evals) == 1
        assert evals[0].accuracy_score >= 0.90

        # Verified vs unverified feedback gating
        u, _ = get_or_create_telegram_user(session, telegram_user_id=501, first_name="Ananya")
        record_student_feedback(session, user_id=u.id, feedback_type="thumbs_down", rating=2, error_category="missing_diagram")
        fb_ver = record_student_feedback(session, user_id=u.id, feedback_type="thumbs_down", rating=1, error_category="incorrect_answer")
        fb_ver.verified_by_reviewer = True
        session.flush()

        summary = summarize_verified_feedback(session)
        assert summary.total_count == 2
        assert summary.verified_count == 1
        assert summary.unverified_ignored_count == 1
        assert summary.category_counts == {"incorrect_answer": 1}

    reset_engine()
