# Security Guide

1. **Webhook & Mini App Auth**
   * `TELEGRAM_WEBHOOK_SECRET` is enforced via constant-time `hmac.compare_digest` (`REQUIRE_WEBHOOK_SECRET=true` default when `APP_ENV=production`).
   * Telegram Mini App `initData` is verified cryptographically using `WebAppData` HMAC-SHA256 and `auth_date` freshness checks (`security/init_data.py`).
   * Telegram user identity relies strictly on numeric `telegram_user_id` (`BigInteger`), never mutable usernames.
2. **Rate Limiting & Cost Quotas**
   * Per-user sliding-window rate limiter (`security/rate_limiter.py`, Redis-backed with memory fallback).
   * Daily per-feature quotas (`usage_quotas` table) for `ai`, `pdf`, `image`, and `voice`.
3. **Upload & Prompt-Injection Hygiene**
   * File extension allowlist & 20 MB upload cap (`security/sanitizer.py`).
   * SSRF protection blocking private/loopback/link-local IP ranges during web image downloads (`image_research/image_download.py`).
   * SVG `<script>` / `on*=` sanitization and prompt-injection filtering on uploaded documents and retrieved RAG chunks.
4. **Data Privacy & Retention**
   * Raw binary voice notes and homework photos are not stored indefinitely in the database.
   * `conversation_messages.expires_at` supports configurable TTL purging (`purge_expired_messages`).
   * Students can export (`/api/users/me/export`) or permanently cascade-delete (`/api/users/me/data`) all personal records.
   * API keys and secrets are never stored in the database or committed to Git.
