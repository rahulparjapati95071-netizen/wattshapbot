# Deployment & Operations Guide (Windows + Docker + Render)

## 1. Local Windows Setup (Without Docker)
1. Activate virtual environment and install dependencies:
   ```powershell
   cd C:\Users\it\whatsapp-stock-bot
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Configure `.env` from `.env.example` (never commit `.env`, and **do not** run `python telegram_bot.py` locally with your production bot token because polling deletes the Render webhook).
3. Run FastAPI locally:
   ```powershell
   uvicorn app:app --host 127.0.0.1 --port 8000 --reload
   ```

## 2. Full Stack Locally via Docker Compose (PostgreSQL 16 + pgvector + Redis + API + Celery)
```powershell
docker compose up --build
```
This starts:
* `postgres` (`pgvector/pgvector:pg16` on port `5432`)
* `redis` (`redis:7-alpine` on port `6379`)
* `api` (runs `alembic upgrade head` then `uvicorn app:app`)
* `worker` (runs `celery -A jobs.celery_app worker --loglevel=info --concurrency=2`)

To run Alembic migrations manually:
```powershell
alembic upgrade head
```

To ingest the starter Class 10 knowledge pack:
```powershell
python -m rag.ingestion --path ./knowledge_base/class10/
```

## 3. Production Deployment (Render + Neon + Redis + Cloudflare R2)
1. Provision **Neon PostgreSQL 16** and enable `vector` (`CREATE EXTENSION IF NOT EXISTS vector;`).
2. Provision **Render Key Value / Upstash Redis** (`REDIS_URL`).
3. Provision a private **Cloudflare R2** bucket (`STORAGE_BACKEND=r2`, `S3_*` vars).
4. Set `APP_ENV=production`, `REQUIRE_WEBHOOK_SECRET=true`, `TELEGRAM_WEBHOOK_SECRET`, `ADMIN_API_KEY`, `DATABASE_URL`, `REDIS_URL`, and provider keys on Render.
5. Deploy Web + Worker services defined in `render.yaml`, preserving `https://wattshapbot.onrender.com/telegram/webhook`.

## 4. Database Backup & Recovery
* **Backup**: `pg_dump "$DATABASE_URL" --format=custom --file=backup_$(date +%Y%m%d).dump`
* **Restore**: `pg_restore --clean --if-exists --dbname="$DATABASE_URL" backup_YYYYMMDD.dump`
* **Git Rollback**: `git checkout baseline-pre-upgrade`
