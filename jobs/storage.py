"""Reusable private object storage adapter (Cloudflare R2 / S3 in production, local disk in dev/Docker)."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Protocol

from config import AppConfig


@dataclass(frozen=True)
class StoredObject:
    """Metadata returned after storing bytes in object or local storage."""

    storage_path: str
    file_hash: str
    size_bytes: int
    backend: str
    deduplicated: bool = False


class StorageAdapter(Protocol):
    """Abstract storage interface for generated PDFs and verified educational images."""

    backend_name: str

    def save_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> StoredObject: ...

    def read_bytes(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> bool: ...

    def get_download_url(self, key: str, expires_seconds: int = 900) -> str: ...


class LocalStorageAdapter:
    """Local filesystem storage adapter for development and Docker volumes."""

    backend_name = "local"

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, key: str) -> Path:
        clean = key.lstrip("/").replace("..", "")
        target = (self.base_dir / clean).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise ValueError("Unsafe storage key path.")
        return target

    def save_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> StoredObject:
        digest = hashlib.sha256(data).hexdigest()
        target = self._resolve_safe(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == digest
        if not existed:
            target.write_bytes(data)
        return StoredObject(
            storage_path=key.lstrip("/"),
            file_hash=digest,
            size_bytes=len(data),
            backend=self.backend_name,
            deduplicated=existed,
        )

    def read_bytes(self, key: str) -> bytes:
        target = self._resolve_safe(key)
        return target.read_bytes()

    def exists(self, key: str) -> bool:
        return self._resolve_safe(key).is_file()

    def delete(self, key: str) -> bool:
        target = self._resolve_safe(key)
        if target.is_file():
            target.unlink()
            return True
        return False

    def get_download_url(self, key: str, expires_seconds: int = 900) -> str:
        return f"local://{key.lstrip('/')}"


class S3StorageAdapter:
    """S3-compatible private bucket storage adapter (Cloudflare R2 / AWS S3)."""

    backend_name = "r2"

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str = "",
        access_key_id: str = "",
        secret_access_key: str = "",
        region: str = "auto",
        client: object | None = None,
    ) -> None:
        if not bucket:
            raise ValueError("S3/R2 bucket name is required.")
        self.bucket = bucket
        self.backend_name = "r2" if "r2.cloudflarestorage.com" in endpoint_url else "s3"
        if client is not None:
            self._client = client
        else:
            import boto3

            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url or None,
                aws_access_key_id=access_key_id or None,
                aws_secret_access_key=secret_access_key or None,
                region_name=region or "auto",
            )

    def exists(self, key: str) -> bool:
        clean_key = key.lstrip("/")
        try:
            self._client.head_object(Bucket=self.bucket, Key=clean_key)
            return True
        except Exception:
            return False

    def save_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> StoredObject:
        clean_key = key.lstrip("/")
        digest = hashlib.sha256(data).hexdigest()
        if self.exists(clean_key):
            return StoredObject(
                storage_path=clean_key,
                file_hash=digest,
                size_bytes=len(data),
                backend=self.backend_name,
                deduplicated=True,
            )
        self._client.put_object(
            Bucket=self.bucket,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
            Metadata={"sha256": digest},
        )
        return StoredObject(
            storage_path=clean_key,
            file_hash=digest,
            size_bytes=len(data),
            backend=self.backend_name,
            deduplicated=False,
        )

    def read_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self.bucket, Key=key.lstrip("/"))
        return resp["Body"].read()

    def delete(self, key: str) -> bool:
        self._client.delete_object(Bucket=self.bucket, Key=key.lstrip("/"))
        return True

    def get_download_url(self, key: str, expires_seconds: int = 900) -> str:
        return str(
            self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key.lstrip("/")},
                ExpiresIn=expires_seconds,
            )
        )


def get_storage_adapter(cfg: AppConfig | None = None) -> StorageAdapter:
    """Return Cloudflare R2 / S3 adapter in production when configured, else LocalStorageAdapter."""
    active = cfg or AppConfig.from_env()
    if active.storage_backend in {"r2", "s3"} and active.s3_bucket and active.s3_access_key_id:
        return S3StorageAdapter(
            bucket=active.s3_bucket,
            endpoint_url=active.s3_endpoint_url,
            access_key_id=active.s3_access_key_id,
            secret_access_key=active.s3_secret_access_key,
            region=active.s3_region,
        )
    return LocalStorageAdapter(active.local_storage_dir)
