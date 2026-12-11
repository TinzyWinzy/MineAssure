"""Executable contract for the assurance ontology.

The baseline graph satisfies every invariant. Each mutation test breaks one
fact and proves the matching invariant detects it. The property tests prove
conservation and determinism over generated cases, not one happy path.
"""

from __future__ import annotations

import json
import random
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from mineassure_assurance.cli import main as cli_main
from mineassure_assurance.entities import (
    Approval,
    AuditEvent,
    Contract,
    Contractor,
    ContractStatus,
    ContractVersion,
    ContractVersionStatus,
    Delegation,
    EvidenceAllocation,
    EvidenceFile,
    EvidenceKind,
    EvidenceSource,
    ExportBatch,
    ExportLine,
    Finding,
    FindingValidation,
    Invoice,
    InvoiceLine,
    LineResult,
    Membership,
    Organisation,
    Outcome,
    PricingModel,
    RateLine,
    ReconciliationRun,
    Reversal,
    ReversalStatus,
    Role,
    RunStatus,
    Severity,
    Site,
    TrustLevel,
    User,
    ValidationStatus,
    WorkRecord,
    WorkRecordStatus,
)
from mineassure_assurance.graph import AssuranceGraph
from mineassure_assurance.invariants import (
    DEFAULT_INVARIANTS,
    EvidenceConservation,
    ValidationLadder,
)
from mineassure_assurance.primitives import (
    AssuranceValueError,
    DateInterval,
    Money,
    Quantity,
    Rate,
)
from mineassure_assurance.snapshot import decode_graph, encode_graph
from mineassure_assurance.verify import verify

USD = "USD"
HOUR = "hour"
JAN1 = date(2026, 1, 1)
JAN1_2027 = date(2027, 1, 1)
FEB1 = date(2026, 2, 1)
FEB15 = date(2026, 2, 15)
MAR1 = date(2026, 3, 1)
T0 = datetime(2026, 2, 10, 8, 0, tzinfo=UTC)
T1 = datetime(2026, 2, 11, 9, 0, tzinfo=UTC)
T2 = datetime(2026, 2, 12, 10, 0, tzinfo=UTC)
T3 = datetime(2026, 2, 13, 11, 0, tzinfo=UTC)
T4 = datetime(2026, 2, 14, 12, 0, tzinfo=UTC)
AS_OF = datetime(2026, 3, 1, tzinfo=UTC)


def _money(value: str) -> Money:
    return Money(Decimal(value), USD)


def _qty(value: str) -> Quantity:
    return Quantity(Decimal(value), HOUR)


def baseline() -> AssuranceGraph:
    graph = AssuranceGraph()
    graph.extend(
        Organisation("org-1", "Demo Mining"),
        Site("site-1", "org-1", "Demo site"),
        User("u-prep", "Preparer"),
        User("u-verifier", "Verifier"),
        User("u-finance", "Finance"),
        User("u-contract", "Contract approver"),
        User("u-admin", "Administrator"),
        Membership(
            "m-1",
            "u-finance",
            "org-1",
            "site-1",
            Role.FINANCE_APPROVER,
            DateInterval(JAN1, JAN1_2027),
        ),
        Contractor("ctr-1", "Demo Contractor", "SUP-1"),
        Contract(
            "contract-1",
            "site-1",
            "ctr-1",
            USD,
            PricingModel.HOURLY,
            ContractStatus.ACTIVE,
        ),
        ContractVersion(
            "cv-1",
            "contract-1",
            1,
            DateInterval(JAN1, JAN1_2027),
            ContractVersionStatus.APPROVED,
            "hash-cv-1",
            T0,
            approved_by="u-contract",
        ),
        RateLine(
            "rl-1",
            "cv-1",
            "EQ-HIRE",
            HOUR,
            Rate(Decimal(240), USD, HOUR),
            DateInterval(JAN1, JAN1_2027),
            cap_quantity=_qty("500"),
        ),
        EvidenceSource(
            "src-1", EvidenceKind.SHIFT_LOG, TrustLevel.PRIMARY, "shift-system"
        ),
        EvidenceFile("ef-1", "src-1", "checksum-ef-1", "text/csv", "u-verifier", T0),
        WorkRecord(
            "wr-1",
            "ef-1",
            "site-1",
            "ctr-1",
            "EQ-HIRE",
            _qty("145"),
            date(2026, 2, 10),
            "day",
            "u-verifier",
            T0,
            WorkRecordStatus.ATTESTED,
        ),
        Invoice(
            "inv-1",
            "ctr-1",
            "site-1",
            "INV-001",
            DateInterval(FEB1, MAR1),
            USD,
            _money("40000"),
            "fingerprint-inv-1",
            "u-prep",
            T1,
        ),
        InvoiceLine(
            "il-1",
            "inv-1",
            "EQ-HIRE",
            _qty("160"),
            Rate(Decimal(250), USD, HOUR),
            _money("40000"),
            DateInterval(FEB1, FEB15),
        ),
        EvidenceAllocation("alloc-1", "wr-1", "il-1", _qty("145"), T2),
        ReconciliationRun(
            "run-1", "snapshot-hash-1", "rules-1", T2, RunStatus.COMPLETED
        ),
        LineResult(
            "lr-1",
            "run-1",
            "il-1",
            _money("40000"),
            _money("34800"),
            _money("0"),
            _money("5200"),
            Outcome.PARTIALLY_SUPPORTED,
            contract_version_id="cv-1",
            rate_line_id="rl-1",
            eligible_quantity=_qty("145"),
        ),
        Delegation(
            "del-1",
            "u-finance",
            "site-1",
            Role.FINANCE_APPROVER,
            _money("100000"),
            DateInterval(JAN1, JAN1_2027),
            "u-admin",
        ),
        Approval(
            "appr-1",
            "lr-1",
            "run-1",
            "u-finance",
            "del-1",
            _money("34800"),
            T3,
            "Rate and quantity independently supported",
            "signature-appr-1",
        ),
        ExportBatch(
            "exp-1",
            "u-finance",
            T4,
            DateInterval(FEB1, MAR1),
            "hash-export-1",
            "signature-export-1",
        ),
        ExportLine("el-1", "exp-1", "il-1", "appr-1", _money("34800")),
        AuditEvent(
            "aud-1",
            "u-finance",
            "approve",
            "Approval",
            "appr-1",
            T3,
            None,
            "hash-appr-1",
            "supported",
        ),
        AuditEvent(
            "aud-2",
            "u-finance",
            "export",
            "ExportBatch",
            "exp-1",
            T4,
            None,
            "hash-export-1",
            "export",
        ),
    )
    return graph


def codes(graph: AssuranceGraph) -> set[str]:
    return set(verify(graph, as_of=AS_OF).by_invariant())


def test_baseline_satisfies_every_invariant() -> None:
    verdict = verify(baseline(), as_of=AS_OF)
    assert verdict.ok(), verdict.summary()
    assert verdict.violations == ()
    assert set(verdict.checked) == {invariant.code for invariant in DEFAULT_INVARIANTS}


def test_verification_is_deterministic() -> None:
    first = verify(baseline(), as_of=AS_OF)
    second = verify(baseline(), as_of=AS_OF)
    assert first == second


def test_snapshot_round_trip_preserves_the_verdict() -> None:
    graph = baseline()
    payload = encode_graph(graph)
    restored = decode_graph(json.loads(json.dumps(payload)))
    assert len(restored) == len(graph)
    assert verify(restored, as_of=AS_OF) == verify(graph, as_of=AS_OF)


def test_i1_ambiguous_rate() -> None:
    graph = baseline()
    graph.add(
        ContractVersion(
            "cv-2",
            "contract-1",
            2,
            DateInterval(JAN1, JAN1_2027),
            ContractVersionStatus.APPROVED,
            "hash-cv-2",
            T0,
        )
    )
    assert "I1" in codes(graph)


def test_i2_evidence_over_allocated() -> None:
    graph = baseline()
    graph.add(
        InvoiceLine(
            "il-2",
            "inv-1",
            "EQ-HIRE",
            _qty("10"),
            Rate(Decimal(240), USD, HOUR),
            _money("2400"),
            DateInterval(FEB1, FEB15),
        )
    )
    graph.add(EvidenceAllocation("alloc-2", "wr-1", "il-2", _qty("10"), T2))
    assert "I2" in codes(graph)


def test_i3_duplicate_allocation() -> None:
    graph = baseline()
    graph.add(EvidenceAllocation("alloc-dup", "wr-1", "il-1", _qty("0"), T2))
    assert "I3" in codes(graph)


def test_i4_support_above_claim() -> None:
    graph = baseline()
    graph.add(
        LineResult(
            "lr-2",
            "run-1",
            "il-1",
            _money("40000"),
            _money("36000"),
            _money("0"),
            _money("4000"),
            Outcome.PARTIALLY_SUPPORTED,
            contract_version_id="cv-1",
            rate_line_id="rl-1",
            eligible_quantity=_qty("145"),
        )
    )
    assert "I4" in codes(graph)


def test_i5_approval_above_support() -> None:
    graph = baseline()
    graph.add(
        Approval(
            "appr-2",
            "lr-1",
            "run-1",
            "u-finance",
            "del-1",
            _money("40000"),
            T3,
            "over support",
            "signature-appr-2",
        )
    )
    assert "I5" in codes(graph)


def test_i6_self_approval() -> None:
    graph = baseline()
    graph.add(
        Invoice(
            "inv-2",
            "ctr-1",
            "site-1",
            "INV-002",
            DateInterval(FEB1, MAR1),
            USD,
            _money("40000"),
            "fingerprint-inv-2",
            "u-finance",
            T1,
        )
    )
    graph.add(
        InvoiceLine(
            "il-2",
            "inv-2",
            "EQ-HIRE",
            _qty("160"),
            Rate(Decimal(250), USD, HOUR),
            _money("40000"),
            DateInterval(FEB1, FEB15),
        )
    )
    graph.add(
        LineResult(
            "lr-2",
            "run-1",
            "il-2",
            _money("40000"),
            _money("34800"),
            _money("0"),
            _money("5200"),
            Outcome.PARTIALLY_SUPPORTED,
        )
    )
    graph.add(
        Approval(
            "appr-2",
            "lr-2",
            "run-1",
            "u-finance",
            "del-1",
            _money("34800"),
            T3,
            "self approval",
            "signature-appr-2",
        )
    )
    assert "I6" in codes(graph)


def test_i7_stale_run() -> None:
    graph = baseline()
    graph.add(
        ReconciliationRun(
            "run-2",
            "snapshot-hash-2",
            "rules-1",
            datetime(2026, 2, 12, 12, tzinfo=UTC),
            RunStatus.COMPLETED,
            supersedes_id="run-1",
        )
    )
    graph.add(
        LineResult(
            "lr-2",
            "run-2",
            "il-1",
            _money("40000"),
            _money("34800"),
            _money("0"),
            _money("5200"),
            Outcome.PARTIALLY_SUPPORTED,
        )
    )
    assert "I7" in codes(graph)


def test_i8_export_tampering() -> None:
    graph = baseline()
    graph.add(ExportLine("el-tampered", "exp-1", "il-1", "appr-1", _money("30000")))
    assert "I8" in codes(graph)


def test_i9_missing_audit_event() -> None:
    graph = baseline()
    stripped = AssuranceGraph()
    for node in graph:
        if isinstance(node, AuditEvent) and node.id == "aud-1":
            continue
        stripped.add(node)
    assert "I9" in codes(stripped)


def test_i10_accusatory_classification() -> None:
    graph = baseline()
    graph.add(
        Finding(
            "find-1", "lr-1", "R001", Severity.HIGH, "confirmed fraud", _money("5200")
        )
    )
    assert "I10" in codes(graph)


def test_i11_negative_amount() -> None:
    graph = baseline()
    graph.add(
        Finding("find-neg", "lr-1", "R001", Severity.LOW, "rate exceeded", _money("-1"))
    )
    assert "I11" in codes(graph)


def test_i12_currency_mismatch() -> None:
    graph = baseline()
    graph.add(
        ExportLine("el-eur", "exp-1", "il-1", "appr-1", Money(Decimal(34800), "EUR"))
    )
    assert "I12" in codes(graph)


def test_i13_future_fact() -> None:
    graph = baseline()
    graph.add(
        AuditEvent(
            "aud-future",
            "u-finance",
            "note",
            "Approval",
            "appr-1",
            datetime(2027, 1, 1, tzinfo=UTC),
            None,
            "hash",
            "future",
        )
    )
    assert "I13" in codes(graph)


def test_i14_reversal_exceeds_approval() -> None:
    graph = baseline()
    graph.add(
        Reversal(
            "rev-1",
            "appr-1",
            _money("40000"),
            "correction",
            ReversalStatus.APPROVED,
            "u-admin",
            T4,
            "u-admin",
            T4,
            "signature-rev-1",
        )
    )
    assert "I14" in codes(graph)


def test_i14_self_reversal_is_denied() -> None:
    graph = baseline()
    graph.add(
        Reversal(
            "rev-self",
            "appr-1",
            _money("100"),
            "correction",
            ReversalStatus.APPROVED,
            "u-finance",
            T4,
            "u-finance",
            T4,
            "signature-rev-self",
        )
    )
    assert "I14" in codes(graph)


def test_valid_reversal_passes() -> None:
    graph = baseline()
    graph.add(
        Reversal(
            "rev-ok",
            "appr-1",
            _money("34800"),
            "duplicate approval",
            ReversalStatus.APPROVED,
            "u-admin",
            T4,
            "u-admin",
            T4,
            "signature-rev-ok",
        )
    )
    assert verify(graph, as_of=AS_OF).ok()


def _validated_finding(
    graph, *, remediation="Check the effective rate line for the service date."
):
    graph.add(
        Finding(
            "find-1",
            "lr-1",
            "R001",
            Severity.MEDIUM,
            "rate exceeded",
            _money("5200"),
            remediation,
        )
    )
    return "find-1"


def test_i15_differential_must_equal_contested_minus_baseline() -> None:
    graph = baseline()
    _validated_finding(graph)
    graph.add(
        FindingValidation(
            "fv-1",
            "find-1",
            ValidationStatus.VALIDATED,
            "u-finance",
            T2,
            "Compared rate and evidence",
            _money("34800"),
            _money("40000"),
            _money("6000"),
        )
    )
    assert "I15" in codes(graph)


def test_i15_confirmation_requires_an_earlier_validation() -> None:
    graph = baseline()
    _validated_finding(graph)
    graph.add(
        FindingValidation(
            "fv-2",
            "find-1",
            ValidationStatus.CONFIRMED,
            "u-finance",
            T3,
            "Confirmed after review",
            _money("34800"),
            _money("40000"),
            _money("5200"),
            signature="sig-2",
        )
    )
    assert "I15" in codes(graph)


def test_i15_a_valid_ladder_passes() -> None:
    graph = baseline()
    _validated_finding(graph)
    graph.add(
        FindingValidation(
            "fv-1",
            "find-1",
            ValidationStatus.VALIDATED,
            "u-finance",
            T2,
            "Compared rate and evidence",
            _money("34800"),
            _money("40000"),
            _money("5200"),
            superseded_by="fv-2",
        )
    )
    graph.add(
        FindingValidation(
            "fv-2",
            "find-1",
            ValidationStatus.CONFIRMED,
            "u-auditor",
            T3,
            "Confirmed after independent review",
            _money("34800"),
            _money("40000"),
            _money("5200"),
            signature="sig-2",
        )
    )
    assert verify(graph, as_of=AS_OF).ok()


def test_i15_validator_cannot_be_the_run_creator() -> None:
    graph = AssuranceGraph()
    graph.add(
        ReconciliationRun(
            "run-x", "hash", "rules-1", T2, RunStatus.COMPLETED, created_by="u-x"
        )
    )
    graph.add(
        LineResult(
            "lr-x",
            "run-x",
            "il-x",
            _money("40000"),
            _money("34800"),
            _money("0"),
            _money("5200"),
            Outcome.PARTIALLY_SUPPORTED,
        )
    )
    graph.add(
        Finding(
            "f-x",
            "lr-x",
            "R001",
            Severity.MEDIUM,
            "rate exceeded",
            _money("5200"),
            "Check the rate line.",
        )
    )
    graph.add(
        FindingValidation(
            "fv-x",
            "f-x",
            ValidationStatus.VALIDATED,
            "u-x",
            T3,
            "Self review",
            _money("34800"),
            _money("40000"),
            _money("5200"),
        )
    )
    assert "I15" in verify(graph, invariants=(ValidationLadder(),)).by_invariant()


def test_i15_only_one_active_validation() -> None:
    graph = baseline()
    _validated_finding(graph)
    graph.add(
        FindingValidation(
            "fv-1",
            "find-1",
            ValidationStatus.VALIDATED,
            "u-finance",
            T2,
            "First review",
            _money("34800"),
            _money("40000"),
            _money("5200"),
        )
    )
    graph.add(
        FindingValidation(
            "fv-2",
            "find-1",
            ValidationStatus.REQUIRES_EVIDENCE,
            "u-auditor",
            T3,
            "Second review",
        )
    )
    assert "I15" in codes(graph)


def test_i16_high_severity_requires_remediation() -> None:
    graph = baseline()
    graph.add(
        Finding(
            "find-high",
            "lr-1",
            "R002",
            Severity.HIGH,
            "quantity exceeded",
            _money("5200"),
        )
    )
    assert "I16" in codes(graph)


def test_i17_suspected_duplicate_candidate_carries_no_quantified_loss() -> None:
    graph = baseline()
    graph.add(
        Finding(
            "find-suspected",
            "lr-1",
            "R003",
            Severity.HIGH,
            "Suspected duplicate candidate matches invoice inv-1",
            None,
            "AP to compare both invoices and the attested work before payment",
        )
    )
    assert "I17" not in codes(graph)

    graph.add(
        Finding(
            "find-suspected-amount",
            "lr-1",
            "R003",
            Severity.HIGH,
            "Suspected duplicate candidate matches invoice inv-2",
            _money("40000"),
            "AP to compare both invoices and the attested work before payment",
        )
    )
    assert "I17" in codes(graph)


def test_i17_suspected_duplicate_candidate_requires_remediation() -> None:
    graph = baseline()
    graph.add(
        Finding(
            "find-suspected-low",
            "lr-1",
            "R003",
            Severity.LOW,
            "suspected duplicate candidate matches invoice inv-1",
        )
    )
    assert "I17" in codes(graph)


def test_validation_snapshot_round_trip() -> None:
    graph = baseline()
    _validated_finding(graph)
    graph.add(
        FindingValidation(
            "fv-1",
            "find-1",
            ValidationStatus.VALIDATED,
            "u-finance",
            T2,
            "Compared rate and evidence",
            _money("34800"),
            _money("40000"),
            _money("5200"),
        )
    )
    restored = decode_graph(json.loads(json.dumps(encode_graph(graph))))
    assert verify(restored) == verify(graph)


def test_conservation_property_over_generated_allocations() -> None:
    rng = random.Random(20261207)
    for _ in range(100):
        total = Decimal(rng.randint(0, 500))
        graph = AssuranceGraph()
        graph.add(EvidenceFile("ef", "src", "sum", "text/csv", "u", T0))
        graph.add(
            EvidenceSource("src", EvidenceKind.SHIFT_LOG, TrustLevel.PRIMARY, "system")
        )
        graph.add(
            WorkRecord(
                "wr",
                "ef",
                "site-1",
                "ctr-1",
                "EQ-HIRE",
                Quantity(total, HOUR),
                date(2026, 2, 10),
                "day",
                "u-verifier",
                T0,
                WorkRecordStatus.ATTESTED,
            )
        )
        allocated = Decimal(0)
        for index in range(5):
            amount = Decimal(rng.randint(0, max(0, int(total - allocated))))
            allocated += amount
            graph.add(
                EvidenceAllocation(
                    f"alloc-{index}", "wr", f"il-{index}", Quantity(amount, HOUR), T2
                )
            )
        verdict = verify(graph, invariants=(EvidenceConservation(),))
        assert verdict.ok(), (total, allocated)
        over = total - allocated + 1
        graph.add(
            EvidenceAllocation("alloc-over", "wr", "il-over", Quantity(over, HOUR), T2)
        )
        verdict = verify(graph, invariants=(EvidenceConservation(),))
        assert not verdict.ok()


def test_money_rejects_currency_mixing() -> None:
    with pytest.raises(AssuranceValueError):
        _ = Money(Decimal(1), USD) + Money(Decimal(1), "EUR")


def test_interval_is_half_open() -> None:
    interval = DateInterval(FEB1, FEB15)
    assert interval.contains(FEB1)
    assert not interval.contains(FEB15)
    assert interval.covers(DateInterval(date(2026, 2, 2), date(2026, 2, 3)))


def test_ontology_document_is_generated_from_the_code() -> None:
    from mineassure_assurance.document import ontology_document

    document = ontology_document()
    assert len(document["nodes"]) >= 20
    assert len(document["invariants"]) == len(DEFAULT_INVARIANTS)
    assert {item["code"] for item in document["invariants"]} == {
        invariant.code for invariant in DEFAULT_INVARIANTS
    }


def test_cli_exit_codes(tmp_path) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps(encode_graph(baseline())), encoding="utf-8")
    assert cli_main(["check", str(good), "--as-of", AS_OF.isoformat()]) == 0

    bad_graph = baseline()
    bad_graph.add(
        Finding("find-neg", "lr-1", "R001", Severity.LOW, "rate exceeded", _money("-1"))
    )
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(encode_graph(bad_graph)), encoding="utf-8")
    assert cli_main(["check", str(bad), "--as-of", AS_OF.isoformat()]) == 1

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert cli_main(["check", str(broken)]) == 2
