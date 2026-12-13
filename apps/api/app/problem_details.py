"""RFC 9457 Problem Details for HTTP API errors.

One machine-readable error shape for every failure path, with a
``problem+json`` media type the client can branch on. ``type`` is
``about:blank`` because no problem-type registry is published for this
API yet, and ``instance`` names the request path so a support report and
a server log line point at the same request.

The legacy ``detail`` and ``error`` members are kept alongside the RFC
fields. The web client already reads them, and removing them would turn
a standards alignment into a breaking change for no benefit.
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

PROBLEM_MEDIA_TYPE = "application/problem+json"

STATUS_TITLES = {
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    409: "Conflict",
    410: "Gone",
    413: "Content Too Large",
    422: "Unprocessable Content",
    429: "Too Many Requests",
    500: "Internal Server Error",
    503: "Service Unavailable",
}


def _request_id(request: Request | None) -> str | None:
    return getattr(request.state, "request_id", None) if request else None


def problem(
    status: int,
    title: str | None = None,
    detail: str | None = None,
    *,
    code: str | None = None,
    request: Request | None = None,
    errors: list | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    title = title or STATUS_TITLES.get(status, "Request failed")
    detail = detail or title
    request_id = _request_id(request)
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path if request else None,
        "code": code or str(status),
        "request_id": request_id,
        # Backward-compatible envelope retained for the existing web client.
        "error": {
            "code": code or str(status),
            "message": detail,
            "request_id": request_id,
        },
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(
        body,
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )
