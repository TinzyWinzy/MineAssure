"""Score the assurance engine against the labeled POC corpus.

The output is a measurement, not a demonstration. Each discrepancy the
corpus declares is either detected, missed or falsely invented, and each
amount outcome is checked against conservation and, where given, the
exact expected figure. A perfect detector scores precision and recall of
1.0. An always-flag detector cannot, because clean and legitimate
scenarios are in the corpus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app.engine import (
    InvoiceFingerprint,
    LineReconciliation,
    find_suspected_duplicate,
    reconcile_line,
)
from app.poc_corpus import CONTRACTOR, Scenario

RULE_CATALOG = ("R001", "R002", "R003", "R004", "R006", "R007", "R008")


@dataclass
class Counts:
    expected: int = 0
    found: int = 0
    true_positive: int = 0

    @property
    def false_positive(self) -> int:
        return self.found - self.true_positive

    @property
    def false_negative(self) -> int:
        return self.expected - self.true_positive

    @property
    def precision(self) -> float:
        return self.true_positive / self.found if self.found else 1.0

    @property
    def recall(self) -> float:
        return self.true_positive / self.expected if self.expected else 1.0


def outcome_of(result: LineReconciliation) -> str:
    if result.unverified_amount > 0:
        return "unverified"
    if result.quantified_variance > 0:
        return "variance"
    return "supported"


@dataclass
class Evaluation:
    scenario_count: int
    rules: dict[str, Counts] = field(default_factory=dict)
    outcome_checked: int = 0
    outcome_correct: int = 0
    candidate_expected: int = 0
    candidate_found: int = 0
    candidate_true_positive: int = 0
    exact_match: int = 0
    invariant_violations: list[str] = field(default_factory=list)
    amount_violations: list[str] = field(default_factory=list)
    outcome_mismatches: list[dict] = field(default_factory=list)
    rule_mismatches: list[dict] = field(default_factory=list)

    @property
    def candidate_false_positive(self) -> int:
        return self.candidate_found - self.candidate_true_positive

    @property
    def candidate_false_negative(self) -> int:
        return self.candidate_expected - self.candidate_true_positive

    @property
    def passing(self) -> bool:
        return (
            not self.invariant_violations
            and not self.amount_violations
            and not self.outcome_mismatches
            and not self.rule_mismatches
            and self.candidate_false_positive == 0
            and self.candidate_false_negative == 0
        )

    def as_dict(self) -> dict:
        return {
            "scenario_count": self.scenario_count,
            "exact_match": self.exact_match,
            "rules": {
                code: {
                    "expected": c.expected,
                    "found": c.found,
                    "true_positive": c.true_positive,
                    "false_positive": c.false_positive,
                    "false_negative": c.false_negative,
                    "precision": round(c.precision, 4),
                    "recall": round(c.recall, 4),
                }
                for code, c in sorted(self.rules.items())
            },
            "outcomes": {
                "checked": self.outcome_checked,
                "correct": self.outcome_correct,
                "accuracy": round(self.outcome_correct / self.outcome_checked, 4)
                if self.outcome_checked
                else None,
            },
            "duplicate_candidates": {
                "expected": self.candidate_expected,
                "found": self.candidate_found,
                "true_positive": self.candidate_true_positive,
                "false_positive": self.candidate_false_positive,
                "false_negative": self.candidate_false_negative,
            },
            "invariant_violations": self.invariant_violations,
            "amount_violations": self.amount_violations,
            "outcome_mismatches": self.outcome_mismatches,
            "rule_mismatches": self.rule_mismatches,
            "passing": self.passing,
        }


def evaluate(
    scenarios: list[Scenario],
    reconcile=reconcile_line,
    find_duplicate=find_suspected_duplicate,
) -> Evaluation:
    evaluation = Evaluation(
        scenario_count=len(scenarios),
        rules={code: Counts() for code in RULE_CATALOG},
    )
    for scenario in scenarios:
        current = InvoiceFingerprint(
            invoice_id=f"inv-{scenario.key}",
            contractor_id=CONTRACTOR,
            supplier_invoice_no=scenario.supplier_invoice_no,
            work_code=scenario.invoice_line.work_code,
            unit=scenario.invoice_line.unit,
            quantity=scenario.invoice_line.quantity,
            unit_price=scenario.invoice_line.unit_price,
            service_date=scenario.invoice_line.service_date,
        )
        candidate = find_duplicate(current, list(scenario.priors))
        result = reconcile(
            scenario.invoice_line,
            scenario.contract_version,
            scenario.verified_qty,
            list(scenario.evidence_work_refs),
            scenario.duplicate_invoice,
            scenario.duplicate_work_ref,
            scenario.service_out_of_contract,
            candidate,
        )

        found = {finding["rule_code"] for finding in result.findings}
        expected = set(scenario.expected_rules)
        for code in expected | found:
            counts = evaluation.rules.setdefault(code, Counts())
            counts.expected += int(code in expected)
            counts.found += int(code in found)
            counts.true_positive += int(code in expected and code in found)
        if found == expected:
            evaluation.exact_match += 1
        else:
            evaluation.rule_mismatches.append(
                {
                    "scenario": scenario.key,
                    "expected": sorted(expected),
                    "found": sorted(found),
                }
            )

        evaluation.candidate_expected += int(scenario.expects_candidate)
        evaluation.candidate_found += int(candidate is not None)
        evaluation.candidate_true_positive += int(
            scenario.expects_candidate and candidate is not None
        )

        actual_outcome = outcome_of(result)
        evaluation.outcome_checked += 1
        if actual_outcome == scenario.expected_outcome:
            evaluation.outcome_correct += 1
        else:
            evaluation.outcome_mismatches.append(
                {
                    "scenario": scenario.key,
                    "expected": scenario.expected_outcome,
                    "actual": actual_outcome,
                }
            )

        invoiced = result.invoiced_amount
        total = (
            result.supported_amount
            + result.unverified_amount
            + result.quantified_variance
        )
        if total != invoiced:
            evaluation.invariant_violations.append(
                f"{scenario.key}: supported+unverified+variance={total} "
                f"but invoiced={invoiced}"
            )
        if any(
            value < Decimal(0)
            for value in (
                result.supported_amount,
                result.unverified_amount,
                result.quantified_variance,
            )
        ):
            evaluation.invariant_violations.append(
                f"{scenario.key}: a reconciled amount is negative"
            )
        if result.supported_amount > invoiced:
            evaluation.invariant_violations.append(
                f"{scenario.key}: supported exceeds invoiced"
            )
        if scenario.expected_amounts:
            for name, expected_text in scenario.expected_amounts.items():
                actual = getattr(result, name)
                if actual != Decimal(expected_text):
                    evaluation.amount_violations.append(
                        f"{scenario.key}: {name} expected {expected_text} got {actual}"
                    )
    return evaluation
