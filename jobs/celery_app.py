"""Celery application configured from REDIS_URL with graceful local fallback."""

from __future__ import annotations

import logging
import os

from celery import Celery

logger = logging.getLogger("study_coach_bot.celery")


def _build_celery_app() -> Celery:
    redis_url = os.environ.get("REDIS_URL", "").strip()
    broker_url = redis_url or "memory://"
    backend_url = redis_url or "cache+memory://"

    app = Celery(
        "cbse_study_coach",
        broker=broker_url,
        backend=backend_url,
        include=["jobs.tasks"],
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=180,
        task_time_limit=240,
        task_always_eager=not bool(redis_url),
        broker_connection_retry_on_startup=True,
    )
    return app


celery_app = _build_celery_app()


def is_celery_enabled() -> bool:
    """Return True when REDIS_URL is configured for durable background worker execution."""
    return bool(os.environ.get("REDIS_URL", "").strip())


def check_redis_health() -> dict[str, object]:
    """Check Redis broker connectivity without exposing credentials."""
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        return {"configured": False, "ok": False}
    try:
        import redis

        client = redis.Redis.from_url(redis_url, socket_connect_timeout=2.0, socket_timeout=2.0)
        pong = bool(client.ping())
        return {"configured": True, "ok": pong}
    except Exception as exc:
        logger.warning("Redis health check failed: %s", exc)
        return {"configured": True, "ok": False, "error": type(exc).__name__}
