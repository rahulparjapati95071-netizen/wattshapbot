"""Security, webhook verification, initData auth, rate limiting, quotas, and prompt sanitization."""

from __future__ import annotations

from security.auth import verify_admin_api_key, verify_telegram_webhook_secret
from security.init_data import TelegramInitDataError, verify_telegram_init_data
from security.quotas import QuotaCheckResult, QuotaExceededError, check_and_consume_quota
from security.rate_limiter import RateLimitResult, check_rate_limit
from security.sanitizer import sanitize_untrusted_text, validate_upload_file

__all__ = [
    "QuotaCheckResult",
    "QuotaExceededError",
    "RateLimitResult",
    "TelegramInitDataError",
    "check_and_consume_quota",
    "check_rate_limit",
    "sanitize_untrusted_text",
    "validate_upload_file",
    "verify_admin_api_key",
    "verify_telegram_init_data",
    "verify_telegram_webhook_secret",
]
