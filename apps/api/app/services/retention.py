"""Bounded retention for operational records.

Audit events are never pruned. They are the Merkle log, and deleting one
invalidates every later checkpoint, so audit retention is archive-only and
follows the customer's written policy. This module prunes only terminal
background job rows. A dead-letter job is kept because it is evidence of a
failure that still needs investigation, and a failed job is kept for the
same reason. Only completed work past its window is removed.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.models import JobRun

PRUNABLE_STATUSES = ("completed",)
DEFAULT_RETENTION_DAYS = 90


def prune_jobs(
    db: Session, *, days: int = DEFAULT_RETENTION_DAYS, dry_run: bool = True
) -> dict:
    """Delete completed jobs older than ``days``. Returns a report."""
    if days < 1:
        raise ValueError("retention days must be at least 1")
    cutoff = datetime.now(UTC) - timedelta(days=days)
    query = db.query(JobRun).filter(
        JobRun.status.in_(PRUNABLE_STATUSES),
        JobRun.completed_at.isnot(None),
        JobRun.completed_at < cutoff,
    )
    candidates = query.count()
    deleted = 0
    if not dry_run:
        deleted = query.delete(synchronize_session=False)
        db.commit()
    return {
        "dry_run": dry_run,
        "cutoff": cutoff.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "days": days,
        "prunable_statuses": list(PRUNABLE_STATUSES),
        "candidates": candidates,
        "deleted": deleted,
        "kept": "running, queued, failed and dead_letter jobs, and all audit events",
    }
