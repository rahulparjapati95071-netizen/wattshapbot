"""Phase 2 tests: storage adapters (Local + S3/R2), job persistence, idempotency, retries, and progress."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch
import uuid

from celery.exceptions import Retry

from database.models import GenerationJob
from database.repository import get_or_create_telegram_user
from database.session import get_db_session, init_database, reset_engine
from jobs.progress import PDF_PROGRESS_STAGES, update_job_progress
from jobs.storage import LocalStorageAdapter, S3StorageAdapter, get_storage_adapter
from jobs.tasks import create_job_record, enqueue_telegram_event, generate_pdf_job_task, process_telegram_event_task
from telegram_bot import extract_telegram_event


def test_local_and_s3_storage_adapters_deduplicate_and_presign(tmp_path: Path):
    local = LocalStorageAdapter(tmp_path / "storage")
    res1 = local.save_bytes("pdfs/u1/notes.pdf", b"%PDF-1.4 sample bytes", content_type="application/pdf")
    res2 = local.save_bytes("pdfs/u1/notes.pdf", b"%PDF-1.4 sample bytes", content_type="application/pdf")
    assert res1.deduplicated is False
    assert res2.deduplicated is True
    assert local.read_bytes(res1.storage_path) == b"%PDF-1.4 sample bytes"
    assert local.exists(res1.storage_path) is True
    assert local.delete(res1.storage_path) is True

    mock_s3 = MagicMock()
    mock_s3.head_object.side_effect = [Exception("NotFound"), {"ContentLength": 10}]
    mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: b"data")}
    mock_s3.generate_presigned_url.return_value = "https://r2.example.com/signed-url"

    r2 = S3StorageAdapter(
        bucket="cbse-coach-private",
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        client=mock_s3,
    )
    assert r2.backend_name == "r2"
    first = r2.save_bytes("pdfs/a.pdf", b"data", content_type="application/pdf")
    second = r2.save_bytes("pdfs/a.pdf", b"data", content_type="application/pdf")
    assert first.deduplicated is False
    assert second.deduplicated is True
    assert r2.read_bytes("pdfs/a.pdf") == b"data"
    assert r2.get_download_url("pdfs/a.pdf") == "https://r2.example.com/signed-url"
    mock_s3.put_object.assert_called_once()


def test_job_persistence_idempotency_progress_and_pdf_task(tmp_path: Path, monkeypatch):
    db_url = f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.delenv("REDIS_URL", raising=False)
    reset_engine()
    init_database(db_url)

    with get_db_session(db_url) as session:
        user, _ = get_or_create_telegram_user(session, telegram_user_id=9191, first_name="Rohan")
        user_id_str = str(user.id)

    j1, new1 = create_job_record(job_type="pdf", user_id=uuid.UUID(user_id_str), idempotency_key="idem-1")
    j2, new2 = create_job_record(job_type="pdf", user_id=uuid.UUID(user_id_str), idempotency_key="idem-1")
    assert new1 is True and new2 is False and j1 == j2

    seen_stages: list[str] = []
    for stage in PDF_PROGRESS_STAGES:
        update_job_progress(stage, job_id=j1, status="running", telegram_notifier=seen_stages.append)
    assert len(seen_stages) == 7

    with get_db_session(db_url) as session:
        job_row = session.get(GenerationJob, j1)
        assert job_row is not None
        assert job_row.progress_stage == "Sending document"

    with patch("coach_client.generate_study_pdf", return_value=(b"%PDF-1.4\n%%EOF", "CBSE_Class10_Light.pdf")):
        out = generate_pdf_job_task.apply(
            kwargs={
                "topic": "Light",
                "user_id_str": user_id_str,
                "job_id_str": str(j1),
                "enable_web_search": False,
            }
        ).get()
        assert out["status"] == "completed"
        assert out["document_id"] != ""
        storage = get_storage_adapter()
        assert storage.exists(out["storage_path"]) is True

    evt = extract_telegram_event({"update_id": 4401, "message": {"chat": {"id": 9191}, "text": "/menu"}})
    assert evt is not None
    with patch("telegram_bot.handle_telegram_event") as mock_handle:
        task_id = enqueue_telegram_event(evt)
        assert task_id is not None
        mock_handle.assert_called_once()

    # Verify process_telegram_event_task records retrying state cleanly on exception
    j_fail, _ = create_job_record(job_type="telegram_text", idempotency_key="fail-1")
    with patch("telegram_bot.handle_telegram_event", side_effect=RuntimeError("boom")):
        try:
            process_telegram_event_task.apply(
                args=[{"chat_id": "1", "event_type": "text", "text": "hi"}, str(j_fail)],
                throw=True,
            )
        except (RuntimeError, Retry):
            pass
    with get_db_session(db_url) as session:
        failed_job = session.get(GenerationJob, j_fail)
        assert failed_job is not None
        assert failed_job.status == "retrying"
        assert "boom" in (failed_job.error_message or "")

    reset_engine()
