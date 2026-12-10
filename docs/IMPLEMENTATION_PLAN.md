# Implementation Plan — CBSE Class 10 AI Study Coach Upgrade

## Phase Breakdown & Scope

| Phase | Scope | Status |
| :--- | :--- | :--- |
| **Phase 0** | Repo inspection, Git checkpoint (`baseline-pre-upgrade` / `backup/pre-upgrade`), audit & architecture docs | **In Progress** |
| **Phase 1** | PostgreSQL (`pgvector`) schema + Alembic migrations, user registration/profile/history repository, webhook secret enforcement, rate limiting, quotas, prompt-injection sanitization | Pending |
| **Phase 2** | Redis + Celery worker, durable `generation_jobs`, exponential backoff retries, idempotency, 7-stage Telegram progress tracking, Cloudflare R2 / local storage adapter | Pending |
| **Phase 3** | `ai_engine/` modular router, versioned prompts, structured schema-validated JSON notes (anti-PYQ fabrication), upgraded `pdf_engine/` + `pymupdf` in `requirements.txt`, >12 MB file fix | Pending |
| **Phase 4** | Mandatory automatic web image discovery (dynamic AI visual requirements, Wikimedia/Openverse, Vision AI relevance check, Pillow/SVG labels, DB+hash cache, inline block-ID placement, attribution) | Pending |
| **Phase 5** | `rag/` multi-format ingestion (PDF/DOCX/TXT/MD/CSV/HTML), heading-aware chunking, Gemini embeddings, hybrid `pgvector` + Postgres FTS + reranking + citations, starter 5-subject NCERT pack + CLI | Pending |
| **Phase 6** | `ml_engine/` subject/chapter/difficulty classifiers, image ranker, feedback processing, 200+ question Class 10 benchmark dataset, model registry & offline evaluation gate | Pending |
| **Phase 7** | `api/` REST endpoints (`/api/users/*`, `/api/notes/*`, `/api/pdf/*`, `/api/jobs/*`, `/api/documents/*`, `/api/feedback`, `/api/rag/*`, `/api/admin/*`) with object-level auth | Pending |
| **Phase 8** | Production hardening, `docker-compose.yml`, `Dockerfile`, updated `render.yaml`, all 12 `docs/` guides, full regression & staging verification | Pending |

## Compatibility & Safety Rules
* Preserve all 10 Telegram commands (`/start`, `/pyq`, `/quiz`, `/notes`, `/pdf`, `/search`, `/image`, `/plan`, `/app`, `/id`), voice/photo/document handling, and existing `coach_client.py` / `pdf_generator.py` public function signatures.
* Keep `DATABASE_URL` and `REDIS_URL` environment-driven with graceful non-destructive fallbacks for unit tests and local dev.
* Never modify or delete the active production Telegram webhook (`https://wattshapbot.onrender.com/telegram/webhook`) during local development.
