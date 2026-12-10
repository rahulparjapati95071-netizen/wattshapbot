"""Phase 7 tests: REST API endpoints, object-level authorization, admin protection, RAG, and deletion."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from database.repository import create_generated_document, get_or_create_telegram_user
from database.session import get_db_session, init_database, reset_engine


def test_dashboard_apis_object_isolation_admin_auth_and_deletion(tmp_path: Path, monkeypatch):
    db_url = f"sqlite:///{(tmp_path / 'api.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ADMIN_API_KEY", "secret-admin-key")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    reset_engine()
    init_database(db_url)

    with get_db_session(db_url) as session:
        u1, _ = get_or_create_telegram_user(session, telegram_user_id=111, first_name="Meera")
        u2, _ = get_or_create_telegram_user(session, telegram_user_id=222, first_name="Arjun")
        doc1 = create_generated_document(
            session,
            user_id=u1.id,
            title="Electricity Notes",
            subject="Science",
            storage_path="pdfs/111/electricity.pdf",
            file_hash="hash111",
            page_count=4,
        )
        doc1_id = str(doc1.id)

    tc = TestClient(app)

    # Registration & profile update
    reg = tc.post("/api/users/register", json={"telegram_user_id": 333, "first_name": "Kiran"})
    assert reg.status_code == 200
    assert reg.json()["created"] is True

    me = tc.get("/api/users/me", headers={"X-Telegram-User-Id": "111"})
    assert me.status_code == 200
    assert me.json()["telegram_user_id"] == 111

    patched = tc.patch(
        "/api/users/me",
        headers={"X-Telegram-User-Id": "111"},
        json={"study_goals": "Score 95% in Boards", "preferred_difficulty": "cbse_exam"},
    )
    assert patched.status_code == 200
    assert patched.json()["profile"]["study_goals"] == "Score 95% in Boards"

    # Object-level authorization: User 1 sees doc1; User 2 gets 404
    own_doc = tc.get(f"/api/documents/{doc1_id}", headers={"X-Telegram-User-Id": "111"})
    assert own_doc.status_code == 200
    assert own_doc.json()["title"] == "Electricity Notes"

    other_doc = tc.get(f"/api/documents/{doc1_id}", headers={"X-Telegram-User-Id": "222"})
    assert other_doc.status_code == 404

    # Usage & history & feedback
    assert tc.get("/api/users/me/usage", headers={"X-Telegram-User-Id": "111"}).status_code == 200
    assert tc.get("/api/users/me/documents", headers={"X-Telegram-User-Id": "111"}).json()["total"] == 1

    fb = tc.post(
        "/api/feedback",
        headers={"X-Telegram-User-Id": "111"},
        json={"document_id": doc1_id, "feedback_type": "thumbs_up", "rating": 5},
    )
    assert fb.status_code == 200

    # PDF job enqueue endpoint
    with patch("coach_client.generate_study_pdf", return_value=(b"%PDF-1.4\n%%EOF", "CBSE_Class10_Optics.pdf")):
        job_res = tc.post(
            "/api/pdf/generate",
            headers={"X-Telegram-User-Id": "111"},
            json={"topic": "Optics", "enable_web_search": False},
        )
        assert job_res.status_code == 200
        job_id = job_res.json()["job_id"]
        assert tc.get(f"/api/jobs/{job_id}", headers={"X-Telegram-User-Id": "111"}).status_code == 200
        assert tc.get(f"/api/jobs/{job_id}", headers={"X-Telegram-User-Id": "222"}).status_code == 404

    # Knowledge sources & RAG query
    assert tc.get("/api/knowledge/sources", headers={"X-Telegram-User-Id": "111"}).status_code == 200
    rag_res = tc.post(
        "/api/rag/query",
        headers={"X-Telegram-User-Id": "111"},
        json={"question": "Unknown topic xyz", "strict_grounding": True},
    )
    assert rag_res.status_code == 200
    assert rag_res.json()["grounded"] is False

    # Admin endpoints require valid X-Admin-Key
    assert tc.get("/api/admin/metrics").status_code == 403
    assert tc.get("/api/admin/metrics", headers={"X-Admin-Key": "wrong"}).status_code == 403
    adm = tc.get("/api/admin/metrics", headers={"X-Admin-Key": "secret-admin-key"})
    assert adm.status_code == 200
    assert adm.json()["users_total"] >= 3
    assert tc.get("/api/admin/evaluations", headers={"X-Admin-Key": "secret-admin-key"}).status_code == 200

    # User data export & deletion
    assert tc.get("/api/users/me/export", headers={"X-Telegram-User-Id": "333"}).status_code == 200
    del_res = tc.delete("/api/users/me/data", headers={"X-Telegram-User-Id": "333"})
    assert del_res.status_code == 200 and del_res.json()["deleted"] is True

    reset_engine()
