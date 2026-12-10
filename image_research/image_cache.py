"""Local disk cache for validated educational image assets and metadata."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
from typing import Any

from sqlalchemy import select

from config import AppConfig
from database.models import EducationalImage
from database.session import get_db_session
from image_research.types import ImageAsset
from jobs.storage import get_storage_adapter

logger = logging.getLogger("study_coach_bot.image_cache")

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "image_cache"
DEFAULT_TTL_DAYS = 14


def make_cache_key(subject: str, chapter: str, concept: str) -> str:
    """Create a deterministic safe cache key for (subject, chapter, concept)."""
    raw = f"{subject.strip().lower()}::{chapter.strip().lower()}::{concept.strip().lower()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    slug = re.sub(r"[^a-z0-9]+", "_", concept.lower()).strip("_")[:32]
    return f"{slug}_{digest}" if slug else digest


class ImageAssetCache:
    """Persistent file + JSON metadata cache for verified educational images."""

    def __init__(self, cache_dir: Path | str | None = None, ttl_days: int = DEFAULT_TTL_DAYS) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
        self.ttl_days = ttl_days
        self.index_path = self.cache_dir / "index.json"

    def _load_index(self) -> dict[str, Any]:
        if not self.index_path.is_file():
            return {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_index(self, index: dict[str, Any]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")

    def get(self, subject: str, chapter: str, concept: str) -> ImageAsset | None:
        """Return a valid, non-expired cached ImageAsset with full license/source metadata."""
        key = make_cache_key(subject, chapter, concept)
        index = self._load_index()
        entry = index.get(key)
        if not isinstance(entry, dict):
            return None

        # Never reuse an image if license or source information is missing
        if not entry.get("license_name") or not entry.get("source_page_url"):
            return None

        ts_raw = str(entry.get("cached_at") or "")
        try:
            cached_at = datetime.fromisoformat(ts_raw)
            if cached_at.tzinfo is None:
                cached_at = cached_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - cached_at > timedelta(days=self.ttl_days):
                return None
        except Exception:
            return None

        img_path = Path(str(entry.get("local_path") or ""))
        if not img_path.is_file():
            return None

        try:
            data_bytes = img_path.read_bytes()
            if not data_bytes:
                return None
            return ImageAsset(
                asset_id=str(entry.get("asset_id") or key),
                local_path=str(img_path),
                original_url=str(entry.get("original_url") or ""),
                source_page_url=str(entry.get("source_page_url") or ""),
                source_name=str(entry.get("source_name") or ""),
                title=str(entry.get("title") or ""),
                creator=str(entry.get("creator") or ""),
                license_name=str(entry.get("license_name") or ""),
                license_url=str(entry.get("license_url") or ""),
                attribution_text=str(entry.get("attribution_text") or ""),
                access_date=str(entry.get("access_date") or ""),
                mime_type=str(entry.get("mime_type") or "image/png"),
                width=int(entry.get("width") or 0),
                height=int(entry.get("height") or 0),
                file_size=len(data_bytes),
                subject=str(entry.get("subject") or subject),
                chapter=str(entry.get("chapter") or chapter),
                concept=str(entry.get("concept") or concept),
                relevance_score=int(entry.get("relevance_score") or 0),
                validation_status=str(entry.get("validation_status") or "approved"),
                origin_type=str(entry.get("origin_type") or "web_verified"),
                caption=str(entry.get("caption") or ""),
                labels=tuple(entry.get("labels") or ()),
                data_bytes=data_bytes,
            )
        except Exception:
            return None

    def put(self, asset: ImageAsset) -> ImageAsset:
        """Persist image bytes and full attribution metadata to disk cache."""
        if not asset.data_bytes or not asset.license_name or not asset.source_page_url:
            return asset

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        key = make_cache_key(asset.subject, asset.chapter, asset.concept)
        ext = "svg" if "svg" in asset.mime_type else ("jpg" if "jpeg" in asset.mime_type else "png")
        img_path = self.cache_dir / f"{key}.{ext}"
        img_path.write_bytes(asset.data_bytes)

        record = asdict(asset)
        record.pop("data_bytes", None)
        record["local_path"] = str(img_path)
        record["labels"] = list(asset.labels)
        record["cached_at"] = datetime.now(timezone.utc).isoformat()

        index = self._load_index()
        index[key] = record
        self._save_index(index)

        # Persist metadata + content hash to PostgreSQL & StorageAdapter when configured
        cfg = AppConfig.from_env()
        if cfg.database_configured and asset.origin_type == "web_verified":
            try:
                digest = hashlib.sha256(asset.data_bytes).hexdigest()
                storage = get_storage_adapter(cfg)
                stored = storage.save_bytes(f"images/{key}.{ext}", asset.data_bytes, content_type=asset.mime_type)
                with get_db_session(cfg.database_url) as session:
                    existing = session.scalar(select(EducationalImage).where(EducationalImage.image_hash == digest))
                    if existing is None:
                        session.add(
                            EducationalImage(
                                topic=asset.concept[:256],
                                chapter=asset.chapter[:128],
                                subject=asset.subject[:64],
                                source_provider=asset.source_name[:64],
                                source_url=asset.original_url[:1024],
                                source_page_url=asset.source_page_url[:1024],
                                creator=asset.creator[:256],
                                licence=asset.license_name[:128],
                                licence_url=asset.license_url[:512],
                                attribution=asset.attribution_text,
                                local_storage_path=stored.storage_path[:512],
                                image_hash=digest,
                                resolution=f"{asset.width}x{asset.height}",
                                relevance_score=float(asset.relevance_score),
                                verification_status=asset.validation_status[:32],
                            )
                        )
            except Exception:
                logger.debug("Optional DB educational_images persistence skipped.", exc_info=True)

        return ImageAsset(
            **{
                **{k: v for k, v in asdict(asset).items() if k not in {"local_path", "labels"}},
                "local_path": str(img_path),
                "labels": asset.labels,
            }
        )
