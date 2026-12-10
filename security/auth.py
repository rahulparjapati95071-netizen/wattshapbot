"""Webhook secret enforcement and administrative API authentication."""

from __future__ import annotations

import hmac


def verify_telegram_webhook_secret(
    provided_secret: str,
    expected_secret: str,
    *,
    require_secret: bool = False,
) -> bool:
    """Verify Telegram X-Telegram-Bot-Api-Secret-Token header using constant-time comparison.

    In production (require_secret=True), an empty expected_secret fails closed.
    """
    expected = (expected_secret or "").strip()
    provided = (provided_secret or "").strip()
    if not expected:
        return not require_secret
    if not provided:
        return False
    return hmac.compare_digest(expected, provided)


def verify_admin_api_key(provided_key: str, expected_key: str) -> bool:
    """Verify admin bearer/header key with fail-closed behavior when unconfigured."""
    expected = (expected_key or "").strip()
    provided = (provided_key or "").strip()
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected, provided)
