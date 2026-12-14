import json
import logging
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException

from app.config import settings
from app.db import engine
from app.metrics import metrics as http_metrics
from app.problem_details import problem
from app.routers.admin import router as admin_router
from app.routers.assurance_memory import router as assurance_memory_router
from app.routers.audit_log import router as audit_log_router
from app.routers.auth import router as auth_router
from app.routers.disputes import router as disputes_router
from app.routers.domain import router as domain_router
from app.routers.imports import router as imports_router
from app.routers.ingestion import router as ingestion_router
from app.routers.jobs import router as jobs_router
from app.routers.outcomes import router as outcomes_router
from app.routers.persistence import router as persistence_router
from app.routers.reconcile import router as reconcile_router
from app.routers.records import router as records_router
from app.routers.signing import router as signing_router
from app.services.access import request_id_context

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
logger = logging.getLogger("mineassure")


def _worker_loop(stop: threading.Event, interval: float) -> None:
    """Drain the job queue in-process. Free hosts cannot run a Worker Service."""
    try:
        from app.worker import run_once
    except Exception:  # pragma: no cover - startup misconfiguration
        logger.exception("In-process worker could not start")
        return
    logger.info("In-process worker started (poll=%ss)", interval)
    while not stop.is_set():
        try:
            run_once()
        except Exception:
            logger.exception("In-process worker iteration failed")
        stop.wait(interval)
    logger.info("In-process worker stopped")


def _assert_rls_subject() -> None:
    """Fail startup in production if the app connection is not subject to RLS.

    Production must connect as ``mineassure_app`` (non-owner, no bypass). If the
    connection is a superuser, has BYPASSRLS, owns the ``invoices`` table, or
    RLS is not enabled on it, row-level security would be silently bypassed and
    cross-tenant isolation would be lost.
    """
    if settings.environment != "production":
        return
    with engine.connect() as c:
        row = c.execute(
            text(
                """
                SELECT r.rolsuper,
                       r.rolbypassrls,
                       (SELECT c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                          FROM pg_class c
                          JOIN pg_namespace n ON n.oid = c.relnamespace
                         WHERE c.relname = 'invoices' AND n.nspname = 'public') AS is_invoice_owner,
                       (SELECT c.relrowsecurity
                          FROM pg_class c
                          JOIN pg_namespace n ON n.oid = c.relnamespace
                         WHERE c.relname = 'invoices' AND n.nspname = 'public') AS rls_enabled
                FROM pg_roles r
                WHERE r.rolname = current_user
                """
            )
        ).one()
    if row.rolsuper or row.rolbypassrls or row.is_invoice_owner or not row.rls_enabled:
        raise RuntimeError(
            "Production database connection is not subject to row-level "
            "security: connect as mineassure_app (non-owner, no BYPASSRLS) and "
            "run migration 0011 so RLS is enabled on invoices."
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.allow_demo_login and settings.environment not in (
        "development",
        "test",
    ):
        logging.getLogger(__name__).warning(
            "ALLOW_DEMO_LOGIN is enabled; password login is limited to "
            "demo.local synthetic accounts"
        )
    _assert_rls_subject()
    stop = threading.Event()
    thread = None
    if settings.worker_in_process:
        interval = float(max(1, settings.worker_poll_seconds))
        thread = threading.Thread(
            target=_worker_loop,
            args=(stop, interval),
            name="mineassure-worker",
            daemon=True,
        )
        thread.start()
    try:
        yield
    finally:
        if thread is not None:
            stop.set()
            thread.join(timeout=5)


app = FastAPI(title="MineAssure API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

PREFIX = settings.api_prefix
app.include_router(auth_router, prefix=PREFIX)
app.include_router(reconcile_router, prefix=PREFIX)
app.include_router(persistence_router, prefix=PREFIX)
app.include_router(assurance_memory_router, prefix=PREFIX)
app.include_router(audit_log_router, prefix=PREFIX)
app.include_router(domain_router, prefix=PREFIX)
app.include_router(disputes_router, prefix=PREFIX)
app.include_router(imports_router, prefix=PREFIX)
app.include_router(admin_router, prefix=PREFIX)
app.include_router(jobs_router, prefix=PREFIX)
app.include_router(records_router, prefix=PREFIX)
app.include_router(ingestion_router, prefix=PREFIX)
app.include_router(outcomes_router, prefix=PREFIX)
app.include_router(signing_router, prefix=PREFIX)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())
    context_token = request_id_context.set(request.state.request_id)
    try:
        response = await call_next(request)
    finally:
        request_id_context.reset(context_token)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'"
    )
    response.headers["Cache-Control"] = "no-store"
    if settings.environment == "production":
        response.headers["Strict-Transport-Security"] = (
            "max-age=63072000; includeSubDomains"
        )
    return response


_rate_buckets: dict[str, deque] = defaultdict(deque)
_RATE_LIMIT = 300
_RATE_WINDOW = 60


@app.middleware("http")
async def request_size_limit(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > 2 * 1024 * 1024:
        return problem(413, detail="Request body too large", request=request)
    return await call_next(request)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if settings.environment in ("test", "development"):
        return await call_next(request)
    client = request.client.host if request.client else "unknown"
    now = time.time()
    bucket = _rate_buckets[client]
    while bucket and bucket[0] < now - _RATE_WINDOW:
        bucket.popleft()
    if len(bucket) >= _RATE_LIMIT:
        return problem(429, detail="Rate limit exceeded", request=request)
    bucket.append(now)
    return await call_next(request)


@app.middleware("http")
async def structured_logging(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    route = request.scope.get("route")
    http_metrics.observe(
        request.method,
        getattr(route, "path", None) or "unmatched",
        response.status_code,
        duration_ms / 1000,
    )
    logger.info(
        json.dumps(
            {
                "request_id": getattr(request.state, "request_id", None),
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
            }
        )
    )
    return response


@app.get("/metrics")
def metrics():
    return PlainTextResponse(
        http_metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return problem(
        exc.status_code,
        detail=str(exc.detail),
        request=request,
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(IntegrityError)
async def conflict_error(request, exc):
    return problem(
        409,
        detail="Conflicting or duplicate record",
        code="conflict",
        request=request,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo credentials or imported source values in the error envelope.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return problem(
        422,
        detail="Request validation failed",
        code="validation",
        request=request,
        errors=errors,
    )


@app.exception_handler(Exception)
async def unhandled_error(request, exc):
    # Log the traceback with the request id, return nothing internal.
    logger.exception(
        "unhandled error request_id=%s path=%s",
        getattr(request.state, "request_id", None),
        request.url.path,
    )
    return problem(500, request=request)


@app.get("/health")
def health():
    return {"status": "ok", "environment": settings.environment}


@app.get("/ready")
def ready():
    try:
        with engine.connect() as c:
            c.execute(__import__("sqlalchemy").text("SELECT 1"))
        return {"status": "ready"}
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
