"""Object storage abstraction.

Pilot implementation: local filesystem. Hosted implementations sit behind
the same interface because serverless filesystems are ephemeral. No business
code should touch the filesystem directly.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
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


class VercelBlobStorage(ObjectStorage):
    """Private Vercel Blob store over the Blob REST API.

    The endpoints and headers follow the official SDK source. Uploads go
    to the Blob API with private access and overwrite allowed, reads go
    to the store host with the read write token, and deletes post the
    blob URL to the delete endpoint. The opener is injectable so tests
    can exercise the request shape without a real store.
    """

    API_BASE = "https://vercel.com/api/blob"

    def __init__(self, token=None, store_id=None, access="private", opener=None):
        self.token = token or os.environ.get("BLOB_READ_WRITE_TOKEN")
        if not self.token:
            raise RuntimeError(
                "BLOB_READ_WRITE_TOKEN is required for STORAGE_BACKEND=vercel"
            )
        candidate = store_id or os.environ.get("BLOB_STORE_ID") or ""
        candidate = candidate.removeprefix("store_")
        if not candidate:
            parts = self.token.split("_")
            candidate = parts[3] if len(parts) > 3 else ""
        if not candidate:
            raise RuntimeError(
                "BLOB_STORE_ID is required when the token carries no store id"
            )
        self.store_id = candidate
        self.access = access
        self._opener = opener or urllib.request.urlopen

    def _key(self, key):
        return key.replace("\\", "/").lstrip("/")

    def _blob_url(self, key):
        quoted = urllib.parse.quote(self._key(key), safe="/-_.")
        return f"https://{self.store_id}.{self.access}.blob.vercel-storage.com/{quoted}"

    def _call(self, request):
        try:
            with self._opener(request, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise FileNotFoundError(request.full_url) from exc
            raise RuntimeError(
                f"Vercel Blob request failed with status {exc.code}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Vercel Blob request failed: {exc.reason}") from exc

    def _auth_headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def _api_headers(self):
        # The Blob API expects the same identifying headers the SDK sends
        # on every API call. Omitting them returns a generic 400.
        return {
            **self._auth_headers(),
            "x-api-version": "13",
            "x-vercel-blob-store-id": self.store_id,
            "x-api-blob-request-id": (
                f"{self.store_id}:{int(time.time() * 1000)}:probe"
            ),
            "x-api-blob-request-attempt": "0",
        }

    def put(self, key, data, content_type=None):
        url = (
            f"{self.API_BASE}/?pathname="
            f"{urllib.parse.quote(self._key(key), safe='/-_.')}"
        )
        headers = {
            **self._api_headers(),
            "x-vercel-blob-access": self.access,
            "x-allow-overwrite": "1",
            "Content-Type": content_type or "application/octet-stream",
        }
        if content_type:
            headers["x-content-type"] = content_type
        request = urllib.request.Request(
            url, data=bytes(data), headers=headers, method="PUT"
        )
        self._call(request)

    def get(self, key):
        request = urllib.request.Request(
            self._blob_url(key), headers=self._auth_headers(), method="GET"
        )
        return self._call(request)

    def exists(self, key):
        query = urllib.parse.urlencode({"url": self._blob_url(key)})
        request = urllib.request.Request(
            f"{self.API_BASE}?{query}", headers=self._api_headers(), method="GET"
        )
        try:
            self._call(request)
            return True
        except FileNotFoundError:
            return False

    def delete(self, key):
        body = json.dumps({"urls": [self._blob_url(key)]}).encode()
        headers = {**self._api_headers(), "Content-Type": "application/json"}
        request = urllib.request.Request(
            f"{self.API_BASE}/delete", data=body, headers=headers, method="POST"
        )
        self._call(request)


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
        blob_token = settings.blob_read_write_token
        blob_store_id = settings.blob_store_id
    else:
        backend = os.environ.get("STORAGE_BACKEND", "local")
        root = os.environ.get("STORAGE_ROOT", "storage")
        bucket = os.environ.get("S3_BUCKET")
        region = os.environ.get("S3_REGION")
        endpoint_url = os.environ.get("S3_ENDPOINT_URL")
        access_key_id = os.environ.get("S3_ACCESS_KEY_ID")
        secret_access_key = os.environ.get("S3_SECRET_ACCESS_KEY")
        blob_token = os.environ.get("BLOB_READ_WRITE_TOKEN")
        blob_store_id = os.environ.get("BLOB_STORE_ID")

    backend = (backend or "local").lower()
    if backend in ("vercel", "blob", "vercel-blob"):
        return VercelBlobStorage(token=blob_token, store_id=blob_store_id)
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
