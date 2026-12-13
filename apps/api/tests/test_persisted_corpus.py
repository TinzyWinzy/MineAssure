"""The POC discrepancy classes through the persisted API path.

The pure engine corpus proves the rule logic. This module proves the same
classes survive persistence, evidence allocation, locking and the approval
gate. Each case runs against a fresh pilot on PostgreSQL, so a passing
case is a database-backed result and not an in-memory one.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from test_persistence import approve, run_invoice

from app.models import Invoice, RateLine

BASE_DATE = datetime(2026, 10, 10, tzinfo=UTC)
OLD_DATE = datetime(2025, 12, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Case:
    name: str
    invoice: dict
    evidence: dict | None = None
    cap: str | None = None
    rules: frozenset[str] = field(default_factory=frozenset)
    amounts: dict = field(default_factory=dict)
    approvable: bool = True


CASES = [
    Case(
        "clean",
        invoice={"hours": "100", "rate": "240", "ref": "PC-CLEAN"},
        evidence={"hours": "100", "ref": "PC-CLEAN"},
        amounts={
            "supported_amount": "24000.00",
            "unverified_amount": "0.00",
            "quantified_variance": "0.00",
        },
    ),
    Case(
        "rate-over",
        invoice={"hours": "100", "rate": "250", "ref": "PC-RATE"},
        evidence={"hours": "100", "ref": "PC-RATE"},
        rules=frozenset({"R001"}),
        amounts={
            "supported_amount": "24000.00",
            "unverified_amount": "0.00",
            "quantified_variance": "1000.00",
        },
    ),
    Case(
        "quantity-over",
        invoice={"hours": "100", "rate": "240", "ref": "PC-QTY"},
        evidence={"hours": "80", "ref": "PC-QTY"},
        rules=frozenset({"R002"}),
        amounts={
            "supported_amount": "19200.00",
            "unverified_amount": "0.00",
            "quantified_variance": "4800.00",
        },
    ),
    Case(
        "missing-evidence",
        invoice={"hours": "10", "rate": "240", "ref": "PC-MISSING"},
        rules=frozenset({"R002", "R007"}),
        amounts={
            "supported_amount": "0.00",
            "unverified_amount": "2400.00",
            "quantified_variance": "0.00",
        },
        approvable=False,
    ),
    Case(
        "unattested-evidence",
        invoice={"hours": "10", "rate": "240", "ref": "PC-UNATTESTED"},
        evidence={"hours": "10", "ref": "PC-UNATTESTED", "status": "unattested"},
        rules=frozenset({"R002", "R007"}),
        amounts={
            "supported_amount": "0.00",
            "unverified_amount": "2400.00",
            "quantified_variance": "0.00",
        },
        approvable=False,
    ),
    Case(
        "cap-exceeded",
        invoice={"hours": "100", "rate": "240", "ref": "PC-CAP"},
        evidence={"hours": "100", "ref": "PC-CAP"},
        cap="90",
        rules=frozenset({"R008"}),
        amounts={
            "supported_amount": "21600.00",
            "unverified_amount": "0.00",
            "quantified_variance": "2400.00",
        },
    ),
    Case(
        "out-of-window",
        invoice={"hours": "10", "rate": "240", "ref": "PC-WINDOW", "when": OLD_DATE},
        evidence={"hours": "10", "ref": "PC-WINDOW", "when": OLD_DATE},
        rules=frozenset({"R004", "R006"}),
        amounts={
            "supported_amount": "0.00",
            "unverified_amount": "2400.00",
            "quantified_variance": "0.00",
        },
        approvable=False,
    ),
]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_persisted_discrepancy(client, db, pilot, case):
    if case.cap:
        rate_line = (
            db.query(RateLine).filter_by(contract_version_id=pilot["cv"].id).first()
        )
        rate_line.cap_hours = Decimal(case.cap)
        db.flush()
    if case.evidence:
        pilot["evidence"](**case.evidence)
    invoice, line = pilot["invoice"](**case.invoice)

    response = run_invoice(client, pilot, invoice)
    assert response.status_code == 200, response.text
    run = response.json()
    result = run["results"][0]

    codes = {finding["rule_code"] for finding in result["findings"]}
    assert codes == set(case.rules)
    for name, expected in case.amounts.items():
        assert Decimal(result[name]) == Decimal(expected), name

    if case.approvable:
        amount = str(Decimal(result["supported_amount"]))
        decision = approve(client, pilot, run, line, amount)
        assert decision.status_code == 200, decision.text
    else:
        decision = approve(client, pilot, run, line, "1")
        assert decision.status_code in (400, 409, 422), decision.text


def _invoice_csv(rows) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "supplier_invoice_no",
            "work_reference",
            "work_code",
            "quantity",
            "service_date",
            "unit",
            "unit_price",
        ]
    )
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def test_uploaded_invoice_rows_keep_their_findings(client, db, pilot):
    rows = [
        ["INV-UP-1", "UP-1", "EQ-HIRE", "100", "2026-10-10", "hour", "240"],
        ["INV-UP-2", "UP-2", "EQ-HIRE", "90", "2026-10-11", "hour", "250"],
        ["INV-UP-3", "UP-3", "EQ-HIRE", "80", "2026-10-12", "hour", "240"],
    ]
    pilot["evidence"](name="UP-1", hours="100", ref="UP-1")
    pilot["evidence"](
        name="UP-2",
        hours="90",
        ref="UP-2",
        when=datetime(2026, 10, 11, tzinfo=UTC),
    )
    pilot["evidence"](
        name="UP-3",
        hours="60",
        ref="UP-3",
        when=datetime(2026, 10, 12, tzinfo=UTC),
    )

    staged = client.post(
        "/api/v1/ingestion/invoice/stage",
        params={
            "org_id": pilot["org"],
            "site_id": pilot["site"],
            "contract_id": pilot["contract"].id,
        },
        files={"file": ("invoices.csv", _invoice_csv(rows))},
        headers=pilot["headers"]("ap_analyst"),
    )
    assert staged.status_code == 200, staged.text
    batch = staged.json()

    mapping = {
        column: column
        for column in (
            "supplier_invoice_no",
            "work_reference",
            "work_code",
            "quantity",
            "service_date",
            "unit",
            "unit_price",
        )
    }
    validated = client.post(
        f"/api/v1/ingestion/{batch['id']}/validate",
        json={"mapping": mapping},
        headers=pilot["headers"]("ap_analyst"),
    )
    assert validated.status_code == 200, validated.text
    committed = client.post(
        f"/api/v1/ingestion/{batch['id']}/commit",
        headers=pilot["headers"]("ap_analyst"),
    )
    assert committed.status_code == 200, committed.text

    expected = {
        "INV-UP-1": (set(), "24000.00", "0.00"),
        "INV-UP-2": ({"R001"}, "21600.00", "900.00"),
        "INV-UP-3": ({"R002"}, "14400.00", "4800.00"),
    }
    for reference, (rules, supported, variance) in expected.items():
        invoice = db.query(Invoice).filter_by(supplier_invoice_no=reference).one()
        response = run_invoice(client, pilot, invoice)
        assert response.status_code == 200, response.text
        result = response.json()["results"][0]
        assert {finding["rule_code"] for finding in result["findings"]} == rules, (
            reference
        )
        assert Decimal(result["supported_amount"]) == Decimal(supported)
        assert Decimal(result["quantified_variance"]) == Decimal(variance)
