"""Retention prunes only terminal job rows and never audit events."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import AuditEvent, JobRun
from app.services.retention import prune_jobs


def make_job(db, status, days_ago):
    moment = datetime.now(UTC) - timedelta(days=days_ago)
    job = JobRun(
        kind="reconciliation",
        status=status,
        created_at=moment - timedelta(minutes=1),
        completed_at=moment,
    )
    db.add(job)
    db.flush()
    return job


def test_only_old_completed_jobs_are_pruned(db):
    old_done = make_job(db, "completed", 120)
    recent_done = make_job(db, "completed", 2)
    old_dead = make_job(db, "dead_letter", 200)
    old_failed = make_job(db, "failed", 200)
    old_queued = make_job(db, "queued", 200)
    old_id = old_done.id
    kept_ids = [recent_done.id, old_dead.id, old_failed.id, old_queued.id]

    dry = prune_jobs(db, days=90, dry_run=True)
    assert dry["candidates"] == 1
    assert dry["deleted"] == 0
    assert db.get(JobRun, old_id) is not None

    applied = prune_jobs(db, days=90, dry_run=False)
    assert applied["deleted"] == 1
    assert db.get(JobRun, old_id) is None
    for kept in kept_ids:
        assert db.get(JobRun, kept) is not None


def test_audit_events_are_never_pruned(db, pilot):
    old_event = AuditEvent(
        org_id=pilot["org"],
        site_id=pilot["site"],
        action="historic.action",
        entity_type="test",
        entity_id="test-entity",
        created_at=datetime(2020, 1, 1, tzinfo=UTC),
    )
    db.add(old_event)
    db.flush()
    make_job(db, "completed", 300)
    prune_jobs(db, days=90, dry_run=False)
    assert db.get(AuditEvent, old_event.id) is not None


def test_retention_window_must_be_positive(db):
    with pytest.raises(ValueError):
        prune_jobs(db, days=0)
