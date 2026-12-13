"""Scoring harness: the real engine passes, degenerate detectors do not."""

from decimal import Decimal

from app.engine import LineReconciliation
from app.poc_corpus import build_corpus
from app.poc_eval import RULE_CATALOG, evaluate


def _result(invoice, findings, *, supported=None, unverified=None, variance=None):
    invoiced = invoice.quantity * invoice.unit_price
    return LineReconciliation(
        invoice_line_id=invoice.line_id,
        invoiced_amount=invoiced,
        supported_amount=supported if supported is not None else Decimal(0),
        unverified_amount=unverified if unverified is not None else invoiced,
        quantified_variance=variance if variance is not None else Decimal(0),
        approved_amount=Decimal(0),
        findings=[{"rule_code": code} for code in findings],
    )


def test_real_engine_passes_every_labeled_scenario():
    report = evaluate(build_corpus())
    assert report.invariant_violations == []
    assert report.amount_violations == []
    assert report.rule_mismatches == []
    assert report.outcome_mismatches == []
    assert report.candidate_false_positive == 0
    assert report.candidate_false_negative == 0
    for code, counts in report.rules.items():
        assert counts.expected > 0, f"{code} was never exercised"
        assert counts.false_positive == 0, code
        assert counts.false_negative == 0, code
    assert report.passing


def test_always_flag_detector_has_false_positives():
    def flag_everything(
        inv, cv, verified, refs, dup=False, dup_work=False, out=False, suspected=None
    ):
        return _result(inv, list(RULE_CATALOG))

    report = evaluate(build_corpus(), reconcile=flag_everything)
    assert not report.passing
    assert any(counts.false_positive > 0 for counts in report.rules.values())
    assert any(counts.precision < 1 for counts in report.rules.values())


def test_never_flag_detector_has_no_recall():
    def flag_nothing(
        inv, cv, verified, refs, dup=False, dup_work=False, out=False, suspected=None
    ):
        return _result(inv, [])

    report = evaluate(build_corpus(), reconcile=flag_nothing)
    assert not report.passing
    assert all(counts.recall == 0 for counts in report.rules.values())


def test_amount_conservation_violation_is_reported():
    def double_count(
        inv, cv, verified, refs, dup=False, dup_work=False, out=False, suspected=None
    ):
        invoiced = inv.quantity * inv.unit_price
        return _result(inv, [], supported=invoiced, unverified=invoiced)

    report = evaluate(build_corpus(), reconcile=double_count)
    assert report.invariant_violations
    assert not report.passing
