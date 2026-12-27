"""Release reproduction against real committed PostgreSQL transactions.

Unlike the normal `db` fixture, this suite overrides get_db with a fresh
SessionLocal() per request and commits normally. It is meant to reproduce the
original P0-001 failure mode under serverless-like short-lived sessions:
successful database writes must not produce a post-commit HTTP 500, and retries
must not duplicate financial mutations.
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import create_access_token, hash_password
from app.db import SessionLocal, get_db
from app.main import app
from app.models import (
    Contract,
    Contractor,
    ContractVersion,
    Membership,
    Organisation,
    OutboxEvent,
    RateLine,
    Site,
    User,
)


@pytest.fixture(scope="session")
def real_committed_database():
    url = os.environ["TEST_DATABASE_URL"]
    if not url.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL must name an isolated _test database")
    os.environ["DATABASE_URL"] = url
    os.environ.setdefault("SECRET_KEY", "test-session-secret-" + "0" * 16)
    os.environ.setdefault("ARGON2_TIME_COST", "1")
    os.environ.setdefault("ARGON2_MEMORY_COST", "8192")
    os.environ.setdefault("ARGON2_PARALLELISM", "1")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[1] / "alembic")
    )
    command.upgrade(config, "head")


@pytest.fixture
def real_client(real_committed_database):
    prefix = uuid4().hex[:12]
    ident = lambda name: f"rel-{prefix}-{name}"
    with SessionLocal() as db:
        org = ident("org")
        site = ident("site")
        db.add(Organisation(id=org, name="P0 release reproduction"))
        db.flush()
        db.add(Site(id=site, org_id=org, name="Site"))
        db.flush()
        password = hash_password("demo")
        users = {}
        for role in (
            "tenant_admin",
            "ap_analyst",
            "finance_approver",
            "auditor",
            "operations_verifier",
            "contract_preparer",
            "contract_approver",
        ):
            uid = ident(role)
            db.add(User(id=uid, email=f"{uid}@demo.local", hashed_password=password))
            db.flush()
            db.add(Membership(user_id=uid, org_id=org, site_id=site, role=role))
            users[role] = uid
        contractor = Contractor(id=ident("contractor"), org_id=org, name="P0 Drilling")
        db.add(contractor)
        db.flush()
        contract = Contract(
            id=ident("contract"),
            org_id=org,
            site_id=site,
            contractor_id=contractor.id,
            title="P0 drilling contract",
        )
        db.add(contract)
        db.flush()
        cv = ContractVersion(
            id=ident("cv"),
            contract_id=contract.id,
            version_no=1,
            status="approved",
            effective_from=datetime(2026, 1, 1, tzinfo=UTC),
            currency="USD",
            lifecycle_status="active",
            approved_by=users["contract_approver"],
        )
        db.add(cv)
        db.flush()
        db.add(
            RateLine(
                contract_version_id=cv.id,
                work_code="DRILL",
                unit="metre",
                rate=Decimal("150.00"),
            )
        )
        db.commit()
        snapshot = {
            "org": org,
            "site": site,
            "users": users,
            "contractor": contractor.id,
        }

    def get_committed_session():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = get_committed_session
    with TestClient(app) as client:
        yield client, snapshot
    app.dependency_overrides.clear()


def _hdr(snapshot: dict, role: str, key: str | None = None) -> dict:
    header = {
        "Authorization": f"Bearer {create_access_token(snapshot['users'][role], [])}"
    }
    if key:
        header["Idempotency-Key"] = key
    return header


def test_committed_contract_evidence_approval_and_idempotent_replay(real_client):
    client, snap = real_client
    org, site = snap["org"], snap["site"]
    payload = {
        "org_id": org,
        "site_id": site,
        "contractor_id": snap["contractor"],
        "title": "P0 reproduction exploration drilling",
        "work_code": "DRILL",
        "unit": "metre",
        "rate": "150.00",
        "currency": "USD",
        "effective_from": "2026-01-01T00:00:00Z",
    }
    r1 = client.post(
        "/api/v1/contracts",
        json=payload,
        headers=_hdr(snap, "contract_preparer", "rel-c-1"),
    )
    r2 = client.post(
        "/api/v1/contracts",
        json=payload,
        headers=_hdr(snap, "contract_preparer", "rel-c-1"),
    )
    assert r1.status_code == 200, r1.text
    assert r2.status_code == 200, r2.text
    assert r1.json() == r2.json()
    contract_id = r1.json()["id"]
    version_id = r1.json()["version_id"]

    conflict = client.post(
        "/api/v1/contracts",
        json={**payload, "rate": "200.00"},
        headers=_hdr(snap, "contract_preparer", "rel-c-1"),
    )
    assert conflict.status_code == 409

    ra1 = client.post(
        f"/api/v1/contracts/{contract_id}/approve?version_id={version_id}",
        headers=_hdr(snap, "contract_approver", "rel-a-1"),
    )
    ra2 = client.post(
        f"/api/v1/contracts/{contract_id}/approve?version_id={version_id}",
        headers=_hdr(snap, "contract_approver", "rel-a-1"),
    )
    assert ra1.status_code == 200, ra1.text
    assert ra2.json() == ra1.json()

    ev = {
        "org_id": org,
        "site_id": site,
        "contract_id": contract_id,
        "work_code": "DRILL",
        "work_reference": "DH-REL-01",
        "quantity": "120",
        "unit": "metre",
        "service_date": "2026-09-01T00:00:00Z",
    }
    re1 = client.post(
        "/api/v1/evidence", json=ev, headers=_hdr(snap, "tenant_admin", "rel-e-1")
    )
    re2 = client.post(
        "/api/v1/evidence", json=ev, headers=_hdr(snap, "tenant_admin", "rel-e-1")
    )
    assert re1.status_code == 200, re1.text
    assert re2.status_code == 200, re2.text
    assert re1.json() == re2.json()

    with SessionLocal() as db:
        # Three distinct mutations (contract, approval, evidence) and no
        # duplicate side effects from the three idempotent replays.
        outbox = db.query(OutboxEvent).filter(OutboxEvent.org_id == org).count()
        assert outbox == 3


def test_concurrent_identical_submissions_do_not_duplicate(real_client):
    client, snap = real_client
    org, site = snap["org"], snap["site"]
    payload = {
        "org_id": org,
        "site_id": site,
        "contractor_id": snap["contractor"],
        "title": "Concurrent P0 drilling",
        "work_code": "DRILL",
        "unit": "metre",
        "rate": "150.00",
        "currency": "USD",
        "effective_from": "2026-01-01T00:00:00Z",
    }
    headers = _hdr(snap, "contract_preparer", "rel-concurrent-1")

    def submit():
        return client.post("/api/v1/contracts", json=payload, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: submit(), range(2)))
    assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
    assert responses[0].json()["id"] == responses[1].json()["id"]
