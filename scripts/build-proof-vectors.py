"""Generate the proof-bundle conformance vectors.

Run from the repository root with the API virtual environment.

    apps/api/.venv/Scripts/python.exe scripts/build-proof-vectors.py

The signing key is generated fresh, so regenerating rewrites every vector.
That is deliberate: the vectors are conformance fixtures, not a trusted
key. A verifier is tested against the JWKS in each vector, never against
the key embedded in the bundle.
"""

import base64
import copy
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root / "apps" / "api"))

from app.attestation import attestation_hash  # noqa: E402
from app.jws import public_jwk, thumbprint  # noqa: E402
from app.proof_bundle import build_proof_bundle  # noqa: E402

DESTINATION = project_root / "packages" / "proof-bundle" / "vectors"
CHECKPOINT_TIME = datetime(2026, 12, 14, 9, 0, 0, tzinfo=UTC)
NOW = CHECKPOINT_TIME + timedelta(seconds=60)
EXPIRED_NOW = CHECKPOINT_TIME + timedelta(hours=1)
ORIGIN = "mineassure/audit/org-demo/site-1"


def golden_payload(decision_hash: str) -> dict:
    return {
        "assurance": {
            "product": "MineAssure",
            "origin": ORIGIN,
            "generated_at": "2026-12-14T08:59:59.000Z",
            "synthetic": True,
        },
        "invoice": {
            "invoice_id": "inv-demo-a",
            "supplier_invoice_no": "ACME-2026-041",
            "contractor_id": "ctr-1",
            "currency": "USD",
            "line": {
                "invoice_line_id": "line-demo-a",
                "work_code": "EQ-HIRE",
                "work_reference": "SHIFT-1010",
                "service_date": "2026-10-10",
                "quantity": "160",
                "unit": "hour",
                "unit_price": "250",
            },
        },
        "contract": {
            "contract_id": "contract-1",
            "contract_version_id": "cv-demo-1",
            "status": "approved",
            "currency": "USD",
            "effective_from": "2026-01-01T00:00:00.000Z",
            "effective_to": None,
            "rate_line": {
                "work_code": "EQ-HIRE",
                "unit": "hour",
                "rate": "240",
                "cap_hours": None,
            },
        },
        "evidence": {
            "verified_quantity": "145",
            "work_records": [
                {
                    "work_record_id": "work-demo-a",
                    "work_reference": "SHIFT-1010",
                    "work_code": "EQ-HIRE",
                    "quantity": "145",
                    "unit": "hour",
                    "service_date": "2026-10-10",
                    "status": "attested",
                    "attested_by": "user-operations-verifier",
                }
            ],
        },
        "calculation": {
            "invoiced_amount": "40000.00",
            "supported_amount": "34800.00",
            "unverified_amount": "0.00",
            "quantified_variance": "5200.00",
            "approved_amount": "30000.00",
            "findings": [
                {"rule_code": "R001", "severity": "medium"},
                {"rule_code": "R002", "severity": "medium"},
            ],
            "rule_set_version": "pilot-1.2",
        },
        "decision": {
            "approval_id": "approval-demo-a",
            "decision": "approved",
            "amount": "30000.00",
            "reason": "Independent synthetic review, partial approval",
            "approver_id": "user-finance-approver",
            "run_id": "run-demo-a",
            "run_version": 1,
            "decided_at": "2026-12-14T08:59:30.000Z",
            "attestation_hash": decision_hash,
            "authorization": {
                "included": True,
                "actor_role": "finance_approver",
                "relied_on": {
                    "role": "finance_approver",
                    "site_id": "site-1",
                    "grant_id": "grant-0001",
                    "scope": "site",
                },
                "matching_grants": [
                    {
                        "grant_id": "grant-0001",
                        "role": "finance_approver",
                        "site_id": "site-1",
                    }
                ],
                "effective_roles": ["finance_approver"],
                "org_id": "org-demo",
                "site_id": "site-1",
                "source_event_id": "event-0007",
            },
        },
    }


def audit_entries(decision_hash: str) -> list[dict]:
    base = datetime(2026, 12, 14, 8, 50, tzinfo=UTC)
    rows = [
        ("invoice.received", "invoices", "inv-demo-a", {"supplier_invoice_no": "ACME-2026-041"}),
        ("evidence.attested", "work_records", "work-demo-a", {"quantity": "145"}),
        ("run.started", "reconciliation_runs", "run-demo-a", {"version": 1}),
        ("run.completed", "reconciliation_runs", "run-demo-a", {"supported": "34800.00"}),
        ("finding.opened", "findings", "finding-demo-1", {"rule_code": "R001"}),
        ("finding.opened", "findings", "finding-demo-2", {"rule_code": "R002"}),
        (
            "approval.recorded",
            "approvals",
            "approval-demo-a",
            {"attestation_hash": decision_hash, "amount": "30000.00"},
        ),
        ("export.created", "export_batches", "export-demo-a", {"total_minor": 3000000}),
        ("audit.checkpoint", "audit_log", ORIGIN, {"tree_size": 8}),
    ]
    return [
        {
            "v": 1,
            "id": f"event-{index + 1:04d}",
            "action": action,
            "actor_id": "user-finance-approver" if action.startswith("approval") else "user-ap_analyst",
            "entity_type": entity_type,
            "entity_id": entity_id,
            "new_value": json.dumps(new_value, sort_keys=True),
            "old_value": None,
            "request_id": f"request-{index + 1:04d}",
            "org_id": "org-demo",
            "site_id": "site-1",
            "created_at": (base + timedelta(minutes=index)).isoformat(timespec="seconds").replace("+00:00", "Z"),
        }
        for index, (action, entity_type, entity_id, new_value) in enumerate(rows)
    ]


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def write(name: str, description: str, expected: str, bundle: dict, jwks: dict, now: datetime) -> None:
    DESTINATION.mkdir(parents=True, exist_ok=True)
    vector = {
        "name": name,
        "description": description,
        "expected": expected,
        "now": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "max_checkpoint_age_seconds": 300,
        "jwks": jwks,
        "bundle": bundle,
    }
    path = DESTINATION / f"{name}.json"
    path.write_text(json.dumps(vector, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(project_root)}")


def main() -> None:
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk = public_jwk(private_key.public_key())
    kid = thumbprint(jwk)
    trusted = {
        "keys": [{**jwk, "kid": kid, "use": "sig", "alg": "ES256"}]
    }
    decision_hash = attestation_hash(
        {"approval_id": "approval-demo-a", "amount": "30000.00", "run_version": 1}
    )
    entries = audit_entries(decision_hash)
    built = build_proof_bundle(
        payload=golden_payload(decision_hash),
        audit_entries=entries,
        decision_index=6,
        private_key=private_key,
        origin=ORIGIN,
        checkpoint_time=CHECKPOINT_TIME,
    )
    bundle = built.bundle

    write(
        "01-valid-golden",
        "A correctly signed bundle with a valid inclusion proof.",
        "valid",
        bundle,
        trusted,
        NOW,
    )

    tampered = copy.deepcopy(bundle)
    tampered["payload"]["calculation"]["approved_amount"] = "31000.00"
    write(
        "02-tampered-approved-amount",
        "The approved amount was edited after signing.",
        "PAYLOAD_MISMATCH",
        tampered,
        trusted,
        NOW,
    )

    wrong_contract = copy.deepcopy(bundle)
    wrong_contract["payload"]["contract"]["contract_version_id"] = "cv-other"
    write(
        "03-wrong-contract-version",
        "The contract version was swapped after signing.",
        "PAYLOAD_MISMATCH",
        wrong_contract,
        trusted,
        NOW,
    )

    broken = copy.deepcopy(bundle)
    node = bytearray(b64url_decode(broken["proof"]["audit_path"][0]))
    node[0] ^= 0x01
    broken["proof"]["audit_path"][0] = b64url(bytes(node))
    write(
        "04-broken-inclusion-proof",
        "One node of the inclusion path was corrupted.",
        "INCLUSION_INVALID",
        broken,
        trusted,
        NOW,
    )

    revoked = {
        "keys": [
            {
                **trusted["keys"][0],
                "revoked_at": "2026-12-14T08:00:00Z",
            }
        ]
    }
    write(
        "05-revoked-signing-key",
        "The trusted JWKS marks the signing key as revoked.",
        "KEY_REVOKED",
        bundle,
        revoked,
        NOW,
    )

    write(
        "06-expired-checkpoint",
        "The checkpoint is older than the maximum accepted age.",
        "CHECKPOINT_STALE",
        bundle,
        trusted,
        EXPIRED_NOW,
    )

    write(
        "07-untrusted-signing-key",
        "The verifier's JWKS does not contain the signing key.",
        "KEY_UNKNOWN",
        bundle,
        {"keys": []},
        NOW,
    )

    # The payload points at event-0007 but the proof is for event-0006.
    # Signature and checkpoint are valid, so only the leaf binding check
    # can catch it.
    mismatched = build_proof_bundle(
        payload=golden_payload(decision_hash),
        audit_entries=entries,
        decision_index=5,
        private_key=private_key,
        origin=ORIGIN,
        checkpoint_time=CHECKPOINT_TIME,
    ).bundle
    write(
        "08-authorization-source-mismatch",
        "The authorization pointer names an event that is not the proven leaf.",
        "AUTHORIZATION_SOURCE_MISMATCH",
        mismatched,
        trusted,
        NOW,
    )

    def resigned(bad_payload: dict) -> dict:
        return build_proof_bundle(
            payload=bad_payload,
            audit_entries=entries,
            decision_index=6,
            private_key=private_key,
            origin=ORIGIN,
            checkpoint_time=CHECKPOINT_TIME,
        ).bundle

    grants_without_relied = copy.deepcopy(golden_payload(decision_hash))
    grants_without_relied["decision"]["authorization"]["relied_on"] = None
    write(
        "09-authorization-grants-without-relied-on",
        "Grants are listed but no relied-on grant is named. Correctly signed.",
        "AUTHORIZATION_INVALID",
        resigned(grants_without_relied),
        trusted,
        NOW,
    )

    unlisted_relied = copy.deepcopy(golden_payload(decision_hash))
    unlisted_relied["decision"]["authorization"]["relied_on"]["grant_id"] = (
        "grant-not-listed"
    )
    write(
        "10-authorization-relied-on-not-listed",
        "The relied-on grant is absent from matching grants. Correctly signed.",
        "AUTHORIZATION_INVALID",
        resigned(unlisted_relied),
        trusted,
        NOW,
    )

    unknown_version = copy.deepcopy(bundle)
    unknown_version["bundle_version"] = "2.0"
    write(
        "11-unknown-bundle-version",
        "A future bundle version must be refused, not misparsed.",
        "VERSION_UNSUPPORTED",
        unknown_version,
        trusted,
        NOW,
    )


if __name__ == "__main__":
    main()
