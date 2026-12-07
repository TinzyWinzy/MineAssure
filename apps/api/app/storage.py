"""Object storage abstraction.

Pilot implementation: local filesystem. Production should provide an S3-compatible
implementation behind the same interface. No business code should touch the
filesystem directly.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from pathlib import Path


class ObjectStorage(ABC):
    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str | None = None) -> None: ...

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...


class LocalStorage(ObjectStorage):
    def __init__(self, root: str | os.PathLike):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Prevent path traversal.
        safe = key.replace("\\", "/").lstrip("/")
        target = (self.root / safe).resolve()
        if self.root.resolve() not in target.parents and target != self.root.resolve():
            raise ValueError("invalid storage key")
        return target

    def put(self, key, data, content_type=None):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key):
        p = self._path(key)
        if not p.is_file():
            raise FileNotFoundError(key)
        return p.read_bytes()

    def exists(self, key):
        return self._path(key).is_file()

    def delete(self, key):
        p = self._path(key)
        if p.is_file():
            p.unlink()


class S3Storage(ObjectStorage):
    """S3-compatible object storage (AWS S3, Cloudflare R2, MinIO, ...).

    Requires ``boto3``. Credentials/endpoint are read from settings/env so the
    same code works locally and on Vercel serverless where the filesystem is
    ephemeral.
    """

    def __init__(
        self,
        bucket,
        region=None,
        endpoint_url=None,
        access_key_id=None,
        secret_access_key=None,
    ):
        try:
            import boto3
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError("boto3 is required for STORAGE_BACKEND=s3") from exc
        session = boto3.Session(
            aws_access_key_id=access_key_id or os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=secret_access_key
            or os.environ.get("AWS_SECRET_ACCESS_KEY"),
            region_name=region or os.environ.get("AWS_REGION"),
        )
        self.bucket = bucket
        self._client = session.client("s3", endpoint_url=endpoint_url)

    def _key(self, key):
        return key.replace("\\\\", "/").lstrip("/")

    def put(self, key, data, content_type=None):
        kwargs = {"Bucket": self.bucket, "Key": self._key(key), "Body": data}
        if content_type:
            kwargs["ContentType"] = content_type
        self._client.put_object(**kwargs)

    def get(self, key):
        try:
            obj = self._client.get_object(Bucket=self.bucket, Key=self._key(key))
        except Exception as exc:
            raise FileNotFoundError(key) from exc
        return obj["Body"].read()

    def exists(self, key):
        try:
            self._client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except Exception:  # noqa: BLE001
            return False

    def delete(self, key):
        self._client.delete_object(Bucket=self.bucket, Key=self._key(key))


def get_storage() -> ObjectStorage:
    settings = None
    try:
        from app.config import settings as _settings

        settings = _settings
    except Exception:  # noqa: BLE001
        settings = None

    if settings is not None:
        backend = settings.storage_backend
        root = settings.storage_root
        bucket = settings.s3_bucket
        region = settings.s3_region
        endpoint_url = settings.s3_endpoint_url
        access_key_id = settings.s3_access_key_id
        secret_access_key = settings.s3_secret_access_key
    else:
        backend = os.environ.get("STORAGE_BACKEND", "local")
        root = os.environ.get("STORAGE_ROOT", "storage")
        bucket = os.environ.get("S3_BUCKET")
        region = os.environ.get("S3_REGION")
        endpoint_url = os.environ.get("S3_ENDPOINT_URL")
        access_key_id = os.environ.get("S3_ACCESS_KEY_ID")
        secret_access_key = os.environ.get("S3_SECRET_ACCESS_KEY")

    backend = (backend or "local").lower()
    if backend == "s3":
        if not bucket:
            raise RuntimeError("S3_BUCKET/s3_bucket is required for STORAGE_BACKEND=s3")
        return S3Storage(
            bucket=bucket,
            region=region,
            endpoint_url=endpoint_url,
            access_key_id=access_key_id,
            secret_access_key=secret_access_key,
        )
    return LocalStorage(root)
