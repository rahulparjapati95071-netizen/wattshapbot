# Test & Verification Report

**Date:** 2026-12-10  
**Command:** `.\.venv\Scripts\python.exe -m pytest -q`  
**Result:** **81 passed, 1 warning in 202.30s (0:03:22)**

---

## Test Suite Coverage

| Test File | Scope Verified |
| :--- | :--- |
| `tests/test_coach_bot.py` | Existing Telegram commands, HTML formatting, webhook, polling, audio intent, PDF & image dispatch (baseline preserved) |
| `tests/test_image_research.py` | Existing Wikimedia/Openverse search, license checks, blur/integrity validation, inline placement, attribution table |
| `tests/test_pdf_engine.py` | Existing A4 cover, dynamic TOC, subject templates, math/SVG rendering, Devanagari shaping, PyMuPDF bounds |
| `tests/test_subject_engine_and_validation.py` | Subject detection, NCERT fact guards, residual LaTeX checks |
| `tests/test_phase1_database_security.py` | Alembic `upgrade head` (all 18 tables), duplicate Telegram user prevention, user document isolation, data export & cascade deletion, duplicate webhook rejection, mandatory prod webhook secret, Telegram `initData` HMAC, rate limiter, daily quotas, prompt sanitizer |
| `tests/test_phase2_jobs_storage.py` | `LocalStorageAdapter` & `S3StorageAdapter` (R2 presigned URLs + SHA-256 deduplication), job idempotency, 7-stage progress persistence, Celery retry status tracking, PDF job execution |
| `tests/test_phase3_ai_pdf.py` | `ModelRouter` fallback chain & configurable models, structured JSON chapter generation, PYQ anti-fabrication, >12 MB PDF upload via Gemini Files API, Hindi Devanagari PDF + PyMuPDF validation report |
| `tests/test_phase4_image_research.py` | Licence gate rejection, Vision AI rejection of mismatched diagrams (skeleton vs. heart), inline section placement, `educational_images` DB persistence, Pillow label overlay |
| `tests/test_phase5_rag.py` | Multi-format parsers (`PDF`, `DOCX`, `TXT`, `MD`, `CSV`, `HTML`), 5-subject starter pack ingestion, SHA-256 deduplication, hybrid retrieval, cited answers, ungrounded refusal, Recall@K/MRR metrics |
| `tests/test_phase6_ml.py` | 250-question Class 10 benchmark dataset, difficulty classifier, controlled train/val/test pipeline with human-approval + baseline-beating gate, model registry rollback, `ModelEvaluation` DB persistence, verified-only feedback gating |
| `tests/test_phase7_api.py` | REST APIs (`/api/users/*`, `/api/pdf/generate`, `/api/jobs/*`, `/api/documents/*`, `/api/feedback`, `/api/rag/query`, `/api/knowledge/sources`, `/api/admin/*`) with object-level & admin auth |
| `tests/test_phase8_e2e_staging.py` | End-to-end voice request ("Make Class 10 Science Life Processes complete notes PDF with all important diagrams in easy English") -> RAG + web image integration -> PyMuPDF validation -> DB persistence -> Telegram `sendDocument` |

## Test Conditions & Remaining Live Verification
* Unit/integration suites use temporary SQLite databases, Celery eager mode when `REDIS_URL` is unset, deterministic hash embeddings in offline RAG tests, and mocked HTTP calls for Gemini/Wikimedia/Telegram APIs.
* Live PostgreSQL 16 + `pgvector` (`TSVECTOR` + `VECTOR(768)`), live Redis broker + Celery worker, and Cloudflare R2 presigned URLs remain to be tested in Docker / staging once `DATABASE_URL`, `REDIS_URL`, and `S3_*` credentials are provisioned.
