# Deployment Plan — Local Docker & Render Production

## 1. Local Development Topology (`docker-compose.yml`)
* `postgres`: PostgreSQL 16 with `pgvector` (`pgvector/pgvector:pg16`)
* `redis`: Redis 7 (`redis:7-alpine`)
* `api`: FastAPI + Uvicorn (`uvicorn app:app --host 0.0.0.0 --port 8000`)
* `worker`: Celery worker (`celery -A jobs.celery_app worker --loglevel=info`)
* Storage: Local filesystem (`./data/storage/`)

## 2. Production Topology (Render + Managed Services)
* **Web Service**: Existing Render Web Service (`wattshapbot.onrender.com`) preserving `https://wattshapbot.onrender.com/telegram/webhook`.
* **Background Worker**: Separate Render Worker running Celery (`celery -A jobs.celery_app worker --loglevel=info --concurrency=2`).
* **Database**: Managed Neon PostgreSQL 16 with `pgvector` (`DATABASE_URL` env var), Alembic migrations (`alembic upgrade head`).
* **Broker / Cache**: Render Key Value or Upstash Redis (`REDIS_URL` env var) verified for Celery broker compatibility.
* **Object Storage**: Cloudflare R2 private bucket (`S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`) with presigned download URLs and local fallback.

## 3. Cost-Control & Cutover Policy
* **No paid provisioning or production deployment without explicit user approval.**
* Graceful compatibility flags allow running full tests and staging locally without touching the active production Telegram bot or webhook.
* Production webhook secret (`TELEGRAM_WEBHOOK_SECRET`) will be enabled alongside Render env-var updates during Phase 8 cutover.
