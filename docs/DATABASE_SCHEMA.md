# Database Schema — PostgreSQL 16 + pgvector

**ORM:** SQLAlchemy 2.x (`DeclarativeBase`, UUID PKs, UTC `TIMESTAMPTZ` timestamps, connection pooling)  
**Migrations:** Alembic (`database/migrations/`)  
**Vector Extension:** `pgvector` (`Vector(768)` for Gemini embeddings)

---

## Tables Overview

1. **`users`**
   * `id` (UUID PK), `telegram_user_id` (BigInteger, unique, indexed), `telegram_username`, `first_name`, `last_name`, `display_name`, `preferred_language` (`en`), `preferred_medium` (`English` | `Hindi`), `class_level` (`Class 10`), `board` (`CBSE`), `academic_session` (`2026-27`), `subscription_plan` (`free`), `account_status` (`active`), `consent_status`, `data_retention_preferences` (JSONB), `created_at`, `updated_at`, `last_active_at`.
2. **`student_profiles`**
   * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE, unique), `class_level`, `board`, `academic_year`, `preferred_subjects` (JSONB), `preferred_difficulty`, `preferred_language`, `study_goals`, `learning_preferences` (JSONB), `created_at`, `updated_at`.
3. **`subscriptions`**
   * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `plan_code`, `status`, `provider`, `starts_at`, `ends_at`, `metadata` (JSONB), `created_at`, `updated_at`.
4. **`usage_quotas`**
   * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `quota_date` (Date), `ai_requests`, `pdf_generations`, `image_searches`, `voice_requests`, `tokens_used`, `estimated_cost_usd`, unique `(user_id, quota_date)`.
5. **`user_activity`**
   * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `activity_type`, `command`, `subject`, `chapter`, `metadata` (JSONB), `created_at`.
6. **`conversation_messages`**
   * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `conversation_id` (indexed), `message_type`, `message_text`, `detected_language`, `detected_intent`, `model_provider`, `model_version`, `token_usage` (JSONB), `expires_at` (retention TTL), `created_at`.
7. **`webhook_events`**
   * `id` (UUID PK), `platform` (`telegram` | `whatsapp`), `external_update_id` (BigInteger, unique per platform), `payload_hash`, `status`, `error_message`, `received_at`, `processed_at`.
8. **`generation_jobs`**
   * `id` (UUID PK), `celery_task_id` (indexed), `idempotency_key` (unique nullable), `user_id` (FK -> `users.id` ON DELETE CASCADE), `job_type`, `status`, `progress_stage`, `retries`, `error_message`, `input_payload` (JSONB), `result_document_id` (FK -> `generated_documents.id` ON DELETE SET NULL), `created_at`, `updated_at`.
9. **`generated_documents`**
   * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `title`, `subject`, `class_level`, `chapter`, `language`, `document_type`, `storage_path`, `file_hash` (SHA-256 indexed), `generation_status`, `model_version`, `prompt_version`, `page_count`, `quality_score`, `validation_report` (JSONB), `created_at`.
10. **`educational_images`**
    * `id` (UUID PK), `topic`, `chapter`, `subject`, `source_provider`, `source_url`, `source_page_url`, `creator`, `licence`, `licence_url`, `attribution`, `local_storage_path`, `image_hash` (SHA-256 indexed), `resolution`, `relevance_score`, `verification_status`, `metadata` (JSONB), `created_at`.
11. **`student_feedback`**
    * `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE), `document_id` (FK -> `generated_documents.id` ON DELETE SET NULL), `message_id` (FK -> `conversation_messages.id` ON DELETE SET NULL), `feedback_type`, `rating`, `feedback_text`, `error_category`, `verified_by_reviewer`, `created_at`.
12. **`knowledge_sources`**, **`knowledge_documents`**, **`knowledge_chunks`**, **`embedding_metadata`**
    * `knowledge_sources`: `id`, `name`, `source_type`, `licence`, `url`, `academic_year`, `is_verified`, `created_at`.
    * `knowledge_documents`: `id`, `source_id` (FK), `title`, `subject`, `class_level`, `chapter`, `file_hash` (unique), `page_count`, `metadata` (JSONB), `ingested_at`.
    * `knowledge_chunks`: `id`, `document_id` (FK ON DELETE CASCADE), `chunk_index`, `heading`, `topic`, `page_number`, `content`, `search_tsv` (`TSVECTOR`), `embedding` (`Vector(768)`), `token_count`, `metadata` (JSONB), `created_at`.
    * `embedding_metadata`: `id`, `provider`, `model_name`, `dimensions`, `created_at`.
13. **`prompt_versions`**, **`model_evaluations`**, **`system_metrics`**
    * Prompt & model tracking, benchmark evaluation scores (`accuracy_score`, `factuality_score`, `retrieval_score`, `image_relevance_score`, `pdf_quality_score`), and latency/cost/failure metrics.
