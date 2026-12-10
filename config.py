"""Centralized environment-driven configuration for CBSE Class 10 AI Study Coach."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from coach_client import DEFAULT_API_BASE, DEFAULT_WEB_URL, load_dotenv_if_present


def normalize_database_url(raw_url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs to SQLAlchemy psycopg3 driver URL."""
    url = (raw_url or "").strip()
    if len(url) >= 2 and url[0] == url[-1] and url[0] in {'"', "'"}:
        url = url[1:-1].strip()
    if not url:
        return ""
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _as_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(raw: str | None, default: int) -> int:
    try:
        return int((raw or "").strip())
    except ValueError:
        return default


@dataclass(frozen=True)
class AppConfig:
    """Typed runtime configuration loaded safely from environment variables."""

    app_env: str
    database_url: str
    redis_url: str
    telegram_bot_token: str
    telegram_webhook_secret: str
    require_webhook_secret: bool
    admin_api_key: str

    # AI providers & configurable model names
    gemini_api_key: str
    google_backup_key: str
    nvidia_api_key: str
    freellm_api_url: str
    freellm_api_key: str
    coach_api_base: str
    web_app_url: str
    gemini_text_model: str
    gemini_lite_model: str
    gemini_vision_model: str
    gemini_embedding_model: str
    gemini_image_model: str
    nvidia_model: str

    # Storage (Cloudflare R2 / S3 or local disk)
    storage_backend: str
    local_storage_dir: Path
    s3_endpoint_url: str
    s3_bucket: str
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_region: str

    # Security, quotas & retention
    rate_limit_per_minute: int
    daily_ai_limit_free: int
    daily_pdf_limit_free: int
    daily_image_limit_free: int
    daily_voice_limit_free: int
    max_upload_bytes: int
    conversation_retention_days: int

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url)

    @property
    def redis_configured(self) -> bool:
        return bool(self.redis_url)

    @classmethod
    def from_env(cls) -> "AppConfig":
        load_dotenv_if_present()
        app_env = (os.environ.get("APP_ENV") or "development").strip().lower()
        base_dir = Path(__file__).resolve().parent
        local_dir = Path(os.environ.get("LOCAL_STORAGE_DIR") or (base_dir / "data" / "storage"))

        return cls(
            app_env=app_env,
            database_url=normalize_database_url(os.environ.get("DATABASE_URL", "")),
            redis_url=os.environ.get("REDIS_URL", "").strip(),
            telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_webhook_secret=os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip(),
            require_webhook_secret=_as_bool(
                os.environ.get("REQUIRE_WEBHOOK_SECRET"),
                default=(app_env == "production"),
            ),
            admin_api_key=os.environ.get("ADMIN_API_KEY", "").strip(),
            gemini_api_key=(
                os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_KEY") or ""
            ).strip(),
            google_backup_key=os.environ.get("GOOGLE_KEY", "").strip(),
            nvidia_api_key=os.environ.get("NVIDIA_KEY", "").strip(),
            freellm_api_url=os.environ.get("FREELLM_API_URL", "").strip().rstrip("/"),
            freellm_api_key=os.environ.get("FREELLM_API_KEY", "").strip(),
            coach_api_base=os.environ.get("COACH_API_BASE", DEFAULT_API_BASE).rstrip("/"),
            web_app_url=os.environ.get("WEB_APP_URL", DEFAULT_WEB_URL).rstrip("/"),
            gemini_text_model=os.environ.get("GEMINI_TEXT_MODEL", "gemini-2.5-flash").strip(),
            gemini_lite_model=os.environ.get("GEMINI_LITE_MODEL", "gemini-flash-lite-latest").strip(),
            gemini_vision_model=os.environ.get("GEMINI_VISION_MODEL", "gemini-2.5-flash").strip(),
            gemini_embedding_model=os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001").strip(),
            gemini_image_model=os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip(),
            nvidia_model=os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b").strip(),
            storage_backend=(os.environ.get("STORAGE_BACKEND") or "local").strip().lower(),
            local_storage_dir=local_dir,
            s3_endpoint_url=os.environ.get("S3_ENDPOINT_URL", "").strip().rstrip("/"),
            s3_bucket=os.environ.get("S3_BUCKET", "").strip(),
            s3_access_key_id=os.environ.get("S3_ACCESS_KEY_ID", "").strip(),
            s3_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY", "").strip(),
            s3_region=os.environ.get("S3_REGION", "auto").strip(),
            rate_limit_per_minute=_as_int(os.environ.get("RATE_LIMIT_PER_MINUTE"), 20),
            daily_ai_limit_free=_as_int(os.environ.get("DAILY_AI_LIMIT_FREE"), 60),
            daily_pdf_limit_free=_as_int(os.environ.get("DAILY_PDF_LIMIT_FREE"), 10),
            daily_image_limit_free=_as_int(os.environ.get("DAILY_IMAGE_LIMIT_FREE"), 20),
            daily_voice_limit_free=_as_int(os.environ.get("DAILY_VOICE_LIMIT_FREE"), 25),
            max_upload_bytes=_as_int(os.environ.get("MAX_UPLOAD_BYTES"), 20 * 1024 * 1024),
            conversation_retention_days=_as_int(os.environ.get("CONVERSATION_RETENTION_DAYS"), 30),
        )
