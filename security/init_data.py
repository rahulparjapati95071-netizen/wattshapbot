"""Cryptographic Telegram Mini App initData verification (HMAC-SHA256)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import parse_qsl


class TelegramInitDataError(ValueError):
    """Raised when Telegram Mini App initData fails HMAC or freshness validation."""


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age_seconds: int = 86400,
    now_ts: int | None = None,
) -> dict[str, Any]:
    """Verify Telegram WebApp initData signature per official Telegram Mini App spec."""
    if not (init_data or "").strip():
        raise TelegramInitDataError("Missing Telegram initData.")
    if not (bot_token or "").strip():
        raise TelegramInitDataError("Bot token is not configured for initData verification.")

    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", "").strip()
    if not received_hash:
        raise TelegramInitDataError("Missing hash in Telegram initData.")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.strip().encode("utf-8"),
        hashlib.sha256,
    ).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        raise TelegramInitDataError("Invalid Telegram initData signature.")

    auth_date_raw = pairs.get("auth_date", "0").strip()
    try:
        auth_date = int(auth_date_raw)
    except ValueError as exc:
        raise TelegramInitDataError("Invalid auth_date in Telegram initData.") from exc

    current_ts = int(time.time()) if now_ts is None else now_ts
    if max_age_seconds > 0 and (current_ts - auth_date) > max_age_seconds:
        raise TelegramInitDataError("Telegram initData has expired.")

    user_obj: dict[str, Any] = {}
    if "user" in pairs and pairs["user"]:
        try:
            parsed_user = json.loads(pairs["user"])
            if isinstance(parsed_user, dict):
                user_obj = parsed_user
        except json.JSONDecodeError as exc:
            raise TelegramInitDataError("Malformed user JSON in initData.") from exc

    return {
        "auth_date": auth_date,
        "query_id": pairs.get("query_id", ""),
        "user": user_obj,
        "raw": pairs,
    }
