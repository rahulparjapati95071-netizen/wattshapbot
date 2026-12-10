"""Per-user sliding-window rate limiter with Redis support and thread-safe memory fallback."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import logging
import os
import threading
import time

logger = logging.getLogger("study_coach_bot.rate_limiter")

_MEM_LOCK = threading.Lock()
_MEM_WINDOWS: dict[str, deque[float]] = {}


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int = 0


def reset_rate_limits() -> None:
    """Clear in-memory rate limit windows (primarily for tests)."""
    with _MEM_LOCK:
        _MEM_WINDOWS.clear()


def check_rate_limit(
    actor_key: str,
    *,
    limit: int = 20,
    window_seconds: int = 60,
    redis_url: str | None = None,
) -> RateLimitResult:
    """Check and record one request for actor_key within a sliding time window."""
    if limit <= 0:
        return RateLimitResult(allowed=True, remaining=0)

    r_url = (redis_url if redis_url is not None else os.environ.get("REDIS_URL", "")).strip()
    if r_url:
        try:
            import redis

            client = redis.Redis.from_url(r_url, socket_connect_timeout=1.5, socket_timeout=1.5)
            now_ms = int(time.time() * 1000)
            cutoff_ms = now_ms - (window_seconds * 1000)
            rkey = f"rl:{actor_key}"
            pipe = client.pipeline()
            pipe.zremrangebyscore(rkey, 0, cutoff_ms)
            pipe.zcard(rkey)
            pipe.zadd(rkey, {f"{now_ms}:{threading.get_ident()}": now_ms})
            pipe.expire(rkey, window_seconds + 5)
            _, current_count, _, _ = pipe.execute()
            if int(current_count) >= limit:
                return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=window_seconds)
            return RateLimitResult(allowed=True, remaining=max(0, limit - int(current_count) - 1))
        except Exception as exc:
            logger.debug("Redis rate limiter unavailable, falling back to memory: %s", exc)

    now = time.monotonic()
    cutoff = now - window_seconds
    with _MEM_LOCK:
        dq = _MEM_WINDOWS.setdefault(actor_key, deque())
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_seconds - (now - dq[0])))
            return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=retry_after)
        dq.append(now)
        return RateLimitResult(allowed=True, remaining=max(0, limit - len(dq)))
