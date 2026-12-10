# REST API Documentation (`/api/*`)

## Authentication
* **Student Endpoints**: Pass `X-Telegram-Init-Data` (HMAC-SHA256 verified against `TELEGRAM_BOT_TOKEN`). In local development/testing (`APP_ENV=development`), `X-Telegram-User-Id` is also accepted; in production, `X-Telegram-Init-Data` (or `X-Internal-Api-Key` matching `ADMIN_API_KEY`) is mandatory.
* **Admin Endpoints**: Pass `X-Admin-Key` matching `ADMIN_API_KEY`.
* **Object-Level Authorization**: Users can only access their own `/api/jobs/{job_id}` and `/api/documents/{document_id}` records.

## Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service, database, and Redis health check |
| `POST` | `/telegram/webhook` | Telegram Bot API webhook (secret-verified) |
| `POST` | `/api/users/register` | Register/retrieve student & `StudentProfile` |
| `GET` | `/api/users/me` | Current student profile |
| `PATCH` | `/api/users/me` | Update preferences, medium, subjects, goals |
| `GET` | `/api/users/me/history` | Paginated conversation history (`limit`, `offset`) |
| `GET` | `/api/users/me/documents` | Paginated generated documents |
| `GET` | `/api/users/me/usage` | Daily AI/PDF/Image/Voice quota usage |
| `GET` | `/api/users/me/export` | Export all personal data as JSON |
| `DELETE` | `/api/users/me/data` | Permanently delete account & cascade rows |
| `POST` | `/api/notes/generate` | Generate schema-validated structured notes |
| `POST` | `/api/pdf/generate` | Enqueue durable PDF generation job (`job_id`) |
| `GET` | `/api/jobs/{job_id}` | Poll job status & 7-stage progress |
| `GET` | `/api/documents/{document_id}` | Document metadata & presigned download URL |
| `POST` | `/api/feedback` | Submit student rating / issue report |
| `POST` | `/api/rag/query` | Hybrid RAG query with source citations |
| `GET` | `/api/knowledge/sources` | List verified knowledge sources |
| `GET` | `/api/admin/metrics` | System counts & verified feedback summary |
| `GET` | `/api/admin/evaluations` | ML benchmark evaluation history |
