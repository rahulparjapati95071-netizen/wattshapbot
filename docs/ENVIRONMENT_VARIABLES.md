# Environment Variables Reference

Never commit `.env` or expose real secret values in documentation or logs.

| Variable | Required | Default / Example | Purpose |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | Yes (prod) | `development` / `production` | Controls strict production auth & validation |
| `REQUIRE_WEBHOOK_SECRET` | Auto | `true` in production | Enforces `X-Telegram-Bot-Api-Secret-Token` |
| `TELEGRAM_BOT_TOKEN` | Yes | *(from @BotFather)* | Telegram Bot API token |
| `TELEGRAM_WEBHOOK_SECRET` | Yes (prod) | *(random secret string)* | Verifies Telegram webhook requests |
| `TELEGRAM_WEBHOOK_BASE_URL` | Optional | `RENDER_EXTERNAL_URL` | Public HTTPS origin for webhook registration |
| `ADMIN_API_KEY` | Yes (prod) | *(random secret string)* | Protects `/api/admin/*` and internal headers |
| `DATABASE_URL` | Yes (prod) | `postgresql+psycopg://...` | PostgreSQL 16 + `pgvector` connection string |
| `REDIS_URL` | Yes (prod) | `redis://...` | Celery broker & sliding-window rate limiter |
| `STORAGE_BACKEND` | Optional | `local` / `r2` / `s3` | Selects local disk vs Cloudflare R2/S3 |
| `LOCAL_STORAGE_DIR` | Optional | `./data/storage` | Local object storage directory |
| `S3_ENDPOINT_URL` | If `r2`/`s3` | `https://<acct>.r2.cloudflarestorage.com` | Cloudflare R2 / S3 endpoint |
| `S3_BUCKET` | If `r2`/`s3` | `cbse-coach-private` | Private bucket name |
| `S3_ACCESS_KEY_ID` | If `r2`/`s3` | *(R2 access key)* | S3/R2 access key ID |
| `S3_SECRET_ACCESS_KEY` | If `r2`/`s3` | *(R2 secret key)* | S3/R2 secret access key |
| `GEMINI_API_KEY` | Recommended | *(Google AI Studio key)* | Primary LLM, Vision, Audio & Embeddings |
| `GOOGLE_KEY` | Optional | *(backup Gemini key)* | Backup Gemini API key |
| `NVIDIA_KEY` | Optional | *(NVIDIA NIM key)* | Fallback LLM (`NVIDIA_MODEL`) |
| `GEMINI_TEXT_MODEL` | Optional | `gemini-2.5-flash` | Configurable primary text model |
| `GEMINI_LITE_MODEL` | Optional | `gemini-flash-lite-latest` | Configurable fast/lite model |
| `GEMINI_VISION_MODEL` | Optional | `gemini-2.5-flash` | Configurable multimodal vision model |
| `GEMINI_EMBEDDING_MODEL` | Optional | `gemini-embedding-001` | Configurable 768-d embedding model |
| `GEMINI_IMAGE_MODEL` | Optional | `gemini-2.5-flash-image` | Configurable image generation model |
| `NVIDIA_MODEL` | Optional | `nvidia/nemotron-3.5-lightning-30b-a3b` | Configurable NVIDIA NIM fallback model |
| `RATE_LIMIT_PER_MINUTE` | Optional | `20` | Max requests per user per 60s |
| `DAILY_AI_LIMIT_FREE` | Optional | `60` | Daily AI requests on free plan |
| `DAILY_PDF_LIMIT_FREE` | Optional | `10` | Daily PDF generations on free plan |
| `DAILY_IMAGE_LIMIT_FREE` | Optional | `20` | Daily image requests on free plan |
| `DAILY_VOICE_LIMIT_FREE` | Optional | `25` | Daily voice/audio requests on free plan |
| `MAX_UPLOAD_BYTES` | Optional | `20971520` | Max upload size (20 MB) |
| `CONVERSATION_RETENTION_DAYS` | Optional | `30` | TTL for stored `conversation_messages` |
