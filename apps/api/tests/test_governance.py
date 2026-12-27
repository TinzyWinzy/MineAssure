"""PRD v1 governance workflows and statutory reference tests."""

from datetime import UTC, datetime
from decimal import Decimal

from app.models import (
    AuditEvent,
    Contract,
    ContractVariation,
    ContractVersion,
    RateLine,
)


def create_change(client, pilot, headers=None, **extra):
    body = {
        "org_id": pilot["org"],
        "site_id": pilot["site"],
        "contract_id": pilot["contract"].id,
        "title": "Add weekend drilling capacity",
        "category": "scope",
        "current_state": "Weekday drilling only",
        "proposed_change": "Add weekend shifts at the contract rate",
        "reason": "Programme must recover two lost shifts",
        "requested_effective_at": "2026-11-01T00:00:00Z",
        "affected_work_code": "EQ-HIRE",
        "rate_delta": "10",
        **extra,
    }
    return client.post(
        "/api/v1/change-requests",
        json=body,
        headers=headers or pilot["headers"]("contract_preparer"),
    )


def transition_change(client, pilot, row_id, status, revision, role, **extra):
    return client.post(
        f"/api/v1/change-requests/{row_id}/transition",
        json={"status": status, "expected_revision": revision, **extra},
        headers=pilot["headers"](role),
    )


def walk_to_approved(client, pilot, row):
    revision = row["revision"]
    steps = [
        ("submitted", "contract_preparer", {}),
        ("completeness_check", "contract_preparer", {}),
        ("technical_commercial_review", "contract_preparer", {}),
        ("approval_pending", "contract_preparer", {}),
        (
            "approved",
            "contract_approver",
            {"decision_notes": "Impact reviewed and approved"},
        ),
    ]
    current = row
    for status, role, extra in steps:
        response = transition_change(
            client, pilot, row["id"], status, revision, role, **extra
        )
        assert response.status_code == 200, (status, response.text)
        current = response.json()
        revision = current["revision"]
    return current


def test_change_lifecycle_creates_new_approved_version_only_at_implementation(
    client, db, pilot
):
    created = create_change(client, pilot)
    assert created.status_code == 200, created.text
    row = created.json()
    assert row["status"] == "draft"
    assert (
        db.query(ContractVersion).filter_by(contract_id=pilot["contract"].id).count()
        == 1
    )

    approved = walk_to_approved(client, pilot, row)
    assert approved["decision_by"] == pilot["users"]["contract_approver"]
    assert approved["resulting_version_id"] is None
    assert (
        db.query(ContractVersion).filter_by(contract_id=pilot["contract"].id).count()
        == 1
    )

    implemented = transition_change(
        client,
        pilot,
        row["id"],
        "implemented",
        approved["revision"],
        "contract_preparer",
    )
    assert implemented.status_code == 200, implemented.text
    body = implemented.json()
    assert body["variation_id"]
    assert body["resulting_version_id"]
    new_version = db.get(ContractVersion, body["resulting_version_id"])
    assert new_version.version_no == 2
    assert new_version.status == "approved"
    rates = db.query(RateLine).filter_by(contract_version_id=new_version.id).all()
    assert [rate.rate for rate in rates] == [Decimal(250)]
    variation = db.get(ContractVariation, body["variation_id"])
    assert variation.status == "approved"
    assert variation.contract_version_id == new_version.id

    closed = transition_change(
        client,
        pilot,
        row["id"],
        "verified_closed",
        body["revision"],
        "operations_verifier",
    )
    assert closed.status_code == 200, closed.text
    actions = {
        event.action for event in db.query(AuditEvent).filter_by(entity_id=row["id"])
    }
    assert "change_request.approved" in actions
    assert "change_request.implemented" in actions


def test_requester_cannot_self_approve_a_change(client, db, pilot):
    created = create_change(client, pilot, headers=pilot["headers"]("tenant_admin"))
    assert created.status_code == 200, created.text
    row = created.json()
    revision = row["revision"]
    for status in (
        "submitted",
        "completeness_check",
        "technical_commercial_review",
        "approval_pending",
    ):
        response = transition_change(
            client, pilot, row["id"], status, revision, "tenant_admin", note="Reviewed"
        )
        assert response.status_code == 200, (status, response.text)
        revision = response.json()["revision"]
    denied = transition_change(
        client,
        pilot,
        row["id"],
        "approved",
        revision,
        "tenant_admin",
        decision_notes="Self approval attempt",
    )
    assert denied.status_code == 403, denied.text


def test_change_invalid_transition_and_stale_revision(client, db, pilot):
    row = create_change(client, pilot).json()
    invalid = transition_change(
        client,
        pilot,
        row["id"],
        "approved",
        1,
        "contract_approver",
        decision_notes="Too soon",
    )
    assert invalid.status_code == 409
    stale = transition_change(
        client, pilot, row["id"], "submitted", 99, "contract_preparer"
    )
    assert stale.status_code == 409


def test_implementation_needs_an_approved_baseline(client, db, pilot):
    contract = Contract(
        id=pilot["id"]("draft-contract"),
        org_id=pilot["org"],
        site_id=pilot["site"],
        contractor_id=pilot["contract"].contractor_id,
        title="Draft only contract",
    )
    db.add(contract)
    db.flush()
    db.add(
        ContractVersion(
            id=pilot["id"]("draft-cv"),
            contract_id=contract.id,
            version_no=1,
            status="draft",
            effective_from=datetime(2026, 1, 1, tzinfo=UTC),
            created_by=pilot["users"]["contract_preparer"],
        )
    )
    db.flush()
    created = create_change(
        client,
        pilot,
        contract_id=contract.id,
        affected_work_code=None,
        rate_delta=None,
    )
    assert created.status_code == 200, created.text
    approved = walk_to_approved(client, pilot, created.json())
    implemented = transition_change(
        client,
        pilot,
        approved["id"],
        "implemented",
        approved["revision"],
        "contract_preparer",
    )
    assert implemented.status_code == 409, implemented.text


def create_clarification(client, pilot, headers=None, **extra):
    body = {
        "org_id": pilot["org"],
        "site_id": pilot["site"],
        "contract_id": pilot["contract"].id,
        "subject": "Weekend rate basis",
        "category": "rate_or_unit",
        "question": "Does the weekend rate include standby?",
        "clause_reference": "Rate schedule clause 4",
        "priority": "high",
        **extra,
    }
    return client.post(
        "/api/v1/clarification-requests",
        json=body,
        headers=headers or pilot["headers"]("operations_verifier"),
    )


def transition_clarification(client, pilot, row_id, status, revision, role, **extra):
    return client.post(
        f"/api/v1/clarification-requests/{row_id}/transition",
        json={"status": status, "expected_revision": revision, **extra},
        headers=pilot["headers"](role),
    )


def test_clarification_lifecycle_and_no_baseline_change(client, db, pilot):
    created = create_clarification(client, pilot)
    assert created.status_code == 200, created.text
    row = created.json()
    submitted = transition_clarification(
        client, pilot, row["id"], "submitted", 1, "operations_verifier"
    )
    assert submitted.status_code == 200, submitted.text
    assigned = transition_clarification(
        client,
        pilot,
        row["id"],
        "assigned",
        submitted.json()["revision"],
        "contract_preparer",
        assigned_to_id=pilot["users"]["ap_analyst"],
    )
    assert assigned.status_code == 200, assigned.text
    responded = transition_clarification(
        client,
        pilot,
        row["id"],
        "response_received",
        assigned.json()["revision"],
        "ap_analyst",
        response="Standby is excluded from the weekend rate",
    )
    assert responded.status_code == 200, responded.text
    assert responded.json()["responder_id"] == pilot["users"]["ap_analyst"]
    reviewed = transition_clarification(
        client,
        pilot,
        row["id"],
        "under_review",
        responded.json()["revision"],
        "ap_analyst",
    )
    assert reviewed.status_code == 200, reviewed.text
    resolved = transition_clarification(
        client,
        pilot,
        row["id"],
        "resolved",
        reviewed.json()["revision"],
        "finance_approver",
        resolution_summary="Clause confirms standby is excluded",
    )
    assert resolved.status_code == 200, resolved.text
    closed = transition_clarification(
        client, pilot, row["id"], "closed", resolved.json()["revision"], "ap_analyst"
    )
    assert closed.status_code == 200, closed.text
    assert (
        db.query(ContractVersion).filter_by(contract_id=pilot["contract"].id).count()
        == 1
    )


def test_clarification_assignment_and_response_guards(client, db, pilot):
    row = create_clarification(client, pilot).json()
    submitted = transition_clarification(
        client, pilot, row["id"], "submitted", 1, "operations_verifier"
    ).json()
    self_assigned = transition_clarification(
        client,
        pilot,
        row["id"],
        "assigned",
        submitted["revision"],
        "contract_preparer",
        assigned_to_id=row["requester_id"],
    )
    assert self_assigned.status_code == 422
    assigned = transition_clarification(
        client,
        pilot,
        row["id"],
        "assigned",
        submitted["revision"],
        "contract_preparer",
        assigned_to_id=pilot["users"]["finance_approver"],
    ).json()
    wrong_responder = transition_clarification(
        client,
        pilot,
        row["id"],
        "response_received",
        assigned["revision"],
        "ap_analyst",
        response="Not the assigned responder",
    )
    assert wrong_responder.status_code == 403
    responded = transition_clarification(
        client,
        pilot,
        row["id"],
        "response_received",
        assigned["revision"],
        "finance_approver",
        response="Assigned responder answer",
    )
    assert responded.status_code == 200, responded.text
    reviewed = transition_clarification(
        client,
        pilot,
        row["id"],
        "under_review",
        responded.json()["revision"],
        "ap_analyst",
    ).json()
    self_resolved = transition_clarification(
        client,
        pilot,
        row["id"],
        "resolved",
        reviewed["revision"],
        "finance_approver",
        resolution_summary="Responder tries to close own answer",
    )
    assert self_resolved.status_code == 403


def create_si(client, pilot, headers=None, **extra):
    body = {
        "org_id": pilot["org"],
        "site_id": pilot["site"],
        "title": "Synthetic mining safety instrument",
        "si_number": "SI 12",
        "si_year": 2026,
        "issuing_authority": "Synthetic issuing authority",
        "enabling_act": "Synthetic Mines Act",
        "status": "current",
        "verification_status": "official_verified",
        "source_url": "https://example.invalid/si-12-2026.pdf",
        "tags": "safety,drilling",
        **extra,
    }
    return client.post(
        "/api/v1/statutory-instruments",
        json=body,
        headers=headers or pilot["headers"]("tenant_admin"),
    )


def test_si_registration_applicability_and_source_verification(client, db, pilot):
    created = create_si(client, pilot)
    assert created.status_code == 200, created.text
    row = created.json()
    assert row["source_verified_by"] == pilot["users"]["tenant_admin"]
    assert row["applicability_status"] == "not_assessed"
    assert "does not determine legal compliance" in row["legal_disclaimer"]

    no_rationale = client.post(
        f"/api/v1/statutory-instruments/{row['id']}/applicability",
        json={"applicability_status": "considered_applicable", "expected_revision": 1},
        headers=pilot["headers"]("contract_approver"),
    )
    assert no_rationale.status_code == 422
    assessed = client.post(
        f"/api/v1/statutory-instruments/{row['id']}/applicability",
        json={
            "applicability_status": "considered_applicable",
            "rationale": "Synthetic provision maps to pilot drilling activity",
            "expected_revision": 1,
        },
        headers=pilot["headers"]("contract_approver"),
    )
    assert assessed.status_code == 200, assessed.text
    assert (
        assessed.json()["applicability_reviewer_id"]
        == pilot["users"]["contract_approver"]
    )

    unverified = create_si(
        client,
        pilot,
        si_number="SI 13",
        verification_status="user_uploaded_unverified",
        source_url=None,
        source_file_ref=None,
    ).json()
    denied = client.post(
        f"/api/v1/statutory-instruments/{unverified['id']}/verify-source",
        json={"verification_status": "official_verified", "expected_revision": 1},
        headers=pilot["headers"]("tenant_admin"),
    )
    assert denied.status_code == 422

    searched = client.get(
        f"/api/v1/statutory-instruments?org_id={pilot['org']}&site_id={pilot['site']}&q=SI%2012",
        headers=pilot["headers"]("auditor"),
    )
    assert searched.status_code == 200, searched.text
    assert [item["id"] for item in searched.json()] == [row["id"]]


def test_amendment_flags_obligations_for_impact_review(client, db, pilot):
    instrument = create_si(client, pilot).json()
    obligation = client.post(
        "/api/v1/regulatory-obligations",
        json={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "statutory_instrument_id": instrument["id"],
            "provision_ref": "Section 4",
            "summary": "Synthetic drilling notice obligation",
            "responsible_owner_id": pilot["users"]["operations_verifier"],
            "required_evidence": "Filed notice copy",
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert obligation.status_code == 200, obligation.text
    obligation = obligation.json()
    assert obligation["evidence_status"] == "not_started"
    assert obligation["impact_review_required"] is False

    amendment = client.post(
        f"/api/v1/statutory-instruments/{instrument['id']}/amendments",
        json={
            "title": "Synthetic mining safety instrument amended",
            "si_number": "SI 12",
            "si_year": 2026,
            "status": "amended",
            "document_version": "2",
            "relationship_type": "amends",
            "source_url": "https://example.invalid/si-12-2026-v2.pdf",
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert amendment.status_code == 200, amendment.text
    assert amendment.json()["supersedes_id"] == instrument["id"]

    obligations = client.get(
        f"/api/v1/regulatory-obligations?org_id={pilot['org']}&site_id={pilot['site']}&impact_review_required=true",
        headers=pilot["headers"]("auditor"),
    )
    assert obligations.status_code == 200, obligations.text
    flagged = obligations.json()
    assert [item["id"] for item in flagged] == [obligation["id"]]

    cleared = client.patch(
        f"/api/v1/regulatory-obligations/{obligation['id']}",
        json={
            "expected_revision": flagged[0]["revision"],
            "status": "evidence_attached",
            "evidence_status": "attached",
            "evidence_refs": "Synthetic notice ref",
            "clear_impact_review": True,
            "note": "Impact reviewed by synthetic pilot team",
        },
        headers=pilot["headers"]("operations_verifier"),
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["impact_review_required"] is False
    assert cleared.json()["evidence_status"] == "attached"

    bad_status = client.patch(
        f"/api/v1/regulatory-obligations/{obligation['id']}",
        json={
            "expected_revision": cleared.json()["revision"],
            "status": "compliant",
            "evidence_status": "reviewed",
        },
        headers=pilot["headers"]("tenant_admin"),
    )
    assert bad_status.status_code == 422


def test_user_directory_is_site_scoped(client, db, pilot):
    listed = client.get(
        f"/api/v1/admin/users?org_id={pilot['org']}&site_id={pilot['site']}",
        headers=pilot["headers"]("ap_analyst"),
    )
    assert listed.status_code == 200, listed.text
    emails = {row["email"] for row in listed.json()}
    assert pilot["users"]["ap_analyst"] + "@demo.local" in emails
    denied = client.get(
        f"/api/v1/admin/users?org_id={pilot['org']}&site_id={pilot['site']}",
        headers=pilot["headers"]("outsider"),
    )
    assert denied.status_code == 403
