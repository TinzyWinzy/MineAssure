"""Vercel Blob adapter request shape against a fake transport.

No real store is contacted. The fake opener records each request and
replays scripted responses or HTTP errors, which proves the endpoints
and headers follow the official SDK contract without needing credentials.
"""

import io
import json
import urllib.error

import pytest

from app.storage import VercelBlobStorage

TOKEN = "vercel_blob_rw_storeABC123_secretsecretsecret"


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, *script):
        self.script = list(script)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        outcome = self.script.pop(0) if self.script else b"{}"
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


def http_error(url, code):
    return urllib.error.HTTPError(url, code, "error", hdrs=None, fp=io.BytesIO(b""))


def headers_of(request):
    return {key.lower(): value for key, value in request.header_items()}


def test_put_uses_private_blob_api_with_overwrite():
    opener = FakeOpener(b'{"url":"x"}')
    storage = VercelBlobStorage(token=TOKEN, opener=opener)
    storage.put("org-1/invoice.csv", b"a,b", content_type="text/csv")

    request = opener.requests[0]
    headers = headers_of(request)
    assert request.get_method() == "PUT"
    assert request.full_url == (
        "https://vercel.com/api/blob/?pathname=org-1/invoice.csv"
    )
    assert headers["authorization"] == f"Bearer {TOKEN}"
    assert headers["x-api-version"] == "13"
    assert headers["x-vercel-blob-store-id"] == "storeABC123"
    assert headers["x-vercel-blob-access"] == "private"
    assert headers["x-allow-overwrite"] == "1"
    assert headers["x-content-type"] == "text/csv"
    assert request.data == b"a,b"


def test_get_reads_from_private_store_host_derived_from_token():
    opener = FakeOpener(b"payload")
    storage = VercelBlobStorage(token=TOKEN, opener=opener)
    assert storage.get("org-1/invoice.csv") == b"payload"

    request = opener.requests[0]
    assert request.get_method() == "GET"
    assert request.full_url == (
        "https://storeABC123.private.blob.vercel-storage.com/org-1/invoice.csv"
    )
    assert headers_of(request)["authorization"] == f"Bearer {TOKEN}"


def test_get_missing_blob_raises_file_not_found():
    url = "https://storeABC123.private.blob.vercel-storage.com/missing.csv"
    opener = FakeOpener(http_error(url, 404))
    storage = VercelBlobStorage(token=TOKEN, opener=opener)
    with pytest.raises(FileNotFoundError):
        storage.get("missing.csv")


def test_exists_uses_head_api_and_delete_posts_blob_url():
    opener = FakeOpener(b"{}", b"{}")
    storage = VercelBlobStorage(token=TOKEN, store_id="store_XYZ", opener=opener)
    assert storage.exists("org-1/invoice.csv") is True
    storage.delete("org-1/invoice.csv")

    head_request, delete_request = opener.requests
    assert head_request.full_url.startswith("https://vercel.com/api/blob?url=")
    assert "store_XYZ.private.blob.vercel-storage.com" not in head_request.full_url
    assert "XYZ.private.blob.vercel-storage.com" in head_request.full_url
    assert delete_request.get_method() == "POST"
    assert delete_request.full_url == "https://vercel.com/api/blob/delete"
    body = json.loads(delete_request.data.decode())
    assert body == {
        "urls": ["https://XYZ.private.blob.vercel-storage.com/org-1/invoice.csv"]
    }


def test_exists_returns_false_on_404_and_missing_token_fails_loudly(monkeypatch):
    opener = FakeOpener(http_error("https://vercel.com/api/blob?url=x", 404))
    storage = VercelBlobStorage(token=TOKEN, opener=opener)
    assert storage.exists("missing.csv") is False

    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        VercelBlobStorage(token=None, store_id="store_X", opener=FakeOpener())
