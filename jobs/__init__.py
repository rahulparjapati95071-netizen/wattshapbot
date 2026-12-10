"""Durable background jobs (Celery + Redis), progress reporting, and object storage adapter."""

from __future__ import annotations

from jobs.celery_app import celery_app, check_redis_health, is_celery_enabled
from jobs.progress import PDF_PROGRESS_STAGES, update_job_progress
from jobs.storage import LocalStorageAdapter, S3StorageAdapter, StorageAdapter, StoredObject, get_storage_adapter

__all__ = [
    "LocalStorageAdapter",
    "PDF_PROGRESS_STAGES",
    "S3StorageAdapter",
    "StorageAdapter",
    "StoredObject",
    "celery_app",
    "check_redis_health",
    "get_storage_adapter",
    "is_celery_enabled",
    "update_job_progress",
]
