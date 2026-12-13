"""Labeled synthetic corpus for a proof of concept of the assurance engine.

Every scenario is constructed from a stated intent (clean, rate overage,
quantity overage, missing evidence, duplicate candidate, and so on) and
carries the finding codes and amount outcome that intent should produce.
The engine is then scored against those labels, so a miss is visible as
a number instead of hidden inside a demo.

All data is synthetic. No customer invoice is used or imitated. The
corpus is deterministic for a given seed, so a reviewer can regenerate it
and a regression changes the score, not the story.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import partial
from random import Random

from app.engine import ContractVersionInput, InvoiceFingerprint, InvoiceLineInput

CONTRACTOR = "ctr-poc"
WORK_CODE = "EQ-HIRE"


@dataclass(frozen=True)
class Scenario:
    key: str
    template: str
    contract_version: ContractVersionInput | None
    invoice_line: InvoiceLineInput
    verified_qty: Decimal
    evidence_work_refs: tuple[str, ...]
    supplier_invoice_no: str
    expected_rules: frozenset[str]
    expected_outcome: str  # supported | variance | unverified
    duplicate_invoice: bool = False
    duplicate_work_ref: bool = False
    service_out_of_contract: bool = False
    priors: tuple[InvoiceFingerprint, ...] = ()
    expects_candidate: bool = False
    expected_amounts: dict[str, str] | None = None
    note: str = ""


def _contract(
    rate: Decimal,
    *,
    unit: str = "hour",
    currency: str = "USD",
    cap: Decimal | None = None,
    status: str = "approved",
) -> ContractVersionInput:
    return ContractVersionInput(
        id="cv-poc",
        status=status,
        effective_from=date(2026, 1, 1),
        effective_to=None,
        currency=currency,
        rate_lines=[
            {
                "work_code": WORK_CODE,
                "unit": unit,
                "rate": rate,
                "cap_hours": cap,
            }
        ],
    )


def _line(
    key: str,
    qty: Decimal,
    rate: Decimal,
    *,
    unit: str = "hour",
    day: int = 10,
    reference: str = "SHIFT-A",
    work_code: str | None = WORK_CODE,
) -> InvoiceLineInput:
    return InvoiceLineInput(
        line_id=f"line-{key}",
        quantity=qty,
        unit=unit,
        unit_price=rate,
        service_date=date(2026, 10, day),
        work_code=work_code,
        work_reference=reference,
    )


def _fingerprint(
    invoice_id: str,
    reference: str,
    qty: Decimal,
    rate: Decimal,
    day: int,
    work_code: str | None = WORK_CODE,
    contractor_id: str = CONTRACTOR,
) -> InvoiceFingerprint:
    return InvoiceFingerprint(
        invoice_id=invoice_id,
        contractor_id=contractor_id,
        supplier_invoice_no=reference,
        work_code=work_code,
        unit="hour",
        quantity=qty,
        unit_price=rate,
        service_date=date(2026, 10, day),
    )


def _append(
    out: list[Scenario],
    template: str,
    *,
    suffix: str,
    rate: Decimal,
    variant: int,
    contract=None,
    no_contract: bool = False,
    line: InvoiceLineInput,
    verified: Decimal,
    refs: tuple[str, ...],
    rules: set[str] | None = None,
    outcome: str = "supported",
    reference: str | None = None,
    **extra,
) -> None:
    out.append(
        Scenario(
            key=f"{template}{suffix}",
            template=template,
            contract_version=None
            if no_contract
            else (contract if contract is not None else _contract(rate)),
            invoice_line=line,
            verified_qty=verified,
            evidence_work_refs=refs,
            supplier_invoice_no=reference or f"INV-{variant}-100",
            expected_rules=frozenset(rules or ()),
            expected_outcome=outcome,
            **extra,
        )
    )


def build_corpus(seed: int = 20261213, variants: int = 3) -> list[Scenario]:
    rng = Random(seed)
    out: list[Scenario] = []

    for variant in range(variants):
        rate = Decimal(rng.choice(["180", "240", "300"]))
        qty = Decimal(rng.choice(["80", "120", "160"]))
        delta_qty = Decimal(rng.choice(["5", "15", "40"]))
        delta_rate = Decimal(rng.choice(["5", "10", "25"]))
        day = rng.randint(1, 28)
        ref = f"SHIFT-{variant}-{day}"
        suffix = f"-v{variant}"
        add = partial(
            _append,
            out,
            suffix=suffix,
            rate=rate,
            variant=variant,
            refs=(ref,),
        )

        # Clean, full evidence, rate and quantity agree.
        add("clean", line=_line(f"clean{suffix}", qty, rate, day=day), verified=qty)

        # Clean partial quantity, fully attested.
        add(
            "clean-partial",
            line=_line(f"partial{suffix}", qty - delta_qty, rate, day=day),
            verified=qty - delta_qty,
        )

        # Invoiced rate above contract rate, quantity fully attested.
        add(
            "rate-over",
            line=_line(f"rate-over{suffix}", qty, rate + delta_rate, day=day),
            verified=qty,
            rules={"R001"},
            outcome="variance",
        )

        # Invoiced rate below contract rate. A finding, but no variance.
        add(
            "rate-under",
            line=_line(f"rate-under{suffix}", qty, rate - delta_rate, day=day),
            verified=qty,
            rules={"R001"},
        )

        # Invoiced quantity above independently attested quantity.
        add(
            "quantity-over",
            line=_line(f"qty-over{suffix}", qty, rate, day=day),
            verified=qty - delta_qty,
            rules={"R002"},
            outcome="variance",
        )

        # No evidence at all, quantity agrees. Unverified, not a variance.
        add(
            "missing-evidence",
            line=_line(f"no-evidence{suffix}", qty, rate, day=day),
            verified=qty,
            refs=(),
            rules={"R007"},
            outcome="unverified",
        )

        # No approved contract at all.
        add(
            "no-contract",
            no_contract=True,
            line=_line(f"no-contract{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R006"},
            outcome="unverified",
        )

        # Contract unit does not match the invoice unit.
        add(
            "unit-mismatch",
            contract=_contract(rate),
            line=_line(f"unit{suffix}", Decimal(10), rate, unit="tonne", day=day),
            verified=Decimal(10),
            rules={"R006"},
            outcome="unverified",
        )

        # Approved contract in a non-USD currency is not supported by the pilot.
        add(
            "non-usd",
            contract=_contract(rate, currency="EUR"),
            line=_line(f"eur{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R006"},
            outcome="unverified",
        )

        # Draft contract is not an approved source.
        add(
            "draft-contract",
            contract=_contract(rate, status="draft"),
            line=_line(f"draft{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R006"},
            outcome="unverified",
        )

        # Service date outside the contract window.
        add(
            "out-of-window",
            line=_line(f"window{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R004"},
            outcome="unverified",
            service_out_of_contract=True,
        )

        # Invoiced quantity above an explicit contract cap.
        add(
            "cap-exceeded",
            contract=_contract(rate, cap=qty - Decimal(10)),
            line=_line(f"cap{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R008"},
            outcome="variance",
        )

        # Exact duplicate invoice reference.
        add(
            "duplicate-invoice",
            line=_line(f"dup-inv{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R003"},
            outcome="unverified",
            duplicate_invoice=True,
        )

        # Same work reference billed by another invoice.
        add(
            "duplicate-work-ref",
            line=_line(f"dup-work{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R003"},
            outcome="unverified",
            duplicate_work_ref=True,
        )

        # Same contractor, code, unit, quantity, rate and date under a new
        # invoice number. A candidate, and no amount changes.
        prior = _fingerprint(f"prior-fp{suffix}", f"OLD-{variant}", qty, rate, day)
        add(
            "suspected-fingerprint",
            line=_line(f"fp{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R003"},
            priors=(prior,),
            expects_candidate=True,
        )

        # Rekeyed reference, case and separators differ.
        prior_ref = _fingerprint(
            f"prior-ref{suffix}",
            f"inv {variant} 0012",
            qty + Decimal(10),
            rate,
            day,
        )
        add(
            "suspected-reference",
            line=_line(f"ref{suffix}", qty, rate, day=day),
            verified=qty,
            rules={"R003"},
            reference=f"INV-{variant}-0012",
            priors=(prior_ref,),
            expects_candidate=True,
        )

        # Legitimate split billing. Same date, rate and code, different
        # quantity. Must not be flagged as a duplicate.
        split_prior = _fingerprint(
            f"prior-split{suffix}", f"SPLIT-{variant}", qty / 2, rate, day
        )
        add(
            "split-billing",
            line=_line(f"split{suffix}", qty, rate, day=day),
            verified=qty,
            reference=f"MAIN-{variant}",
            priors=(split_prior,),
        )

        # Same fingerprint but a different contractor. Must not match.
        other_contractor = _fingerprint(
            f"prior-other{suffix}",
            f"OTHER-{variant}",
            qty,
            rate,
            day,
            contractor_id="ctr-other",
        )
        add(
            "other-contractor",
            line=_line(f"other{suffix}", qty, rate, day=day),
            verified=qty,
            reference=f"OTHER-CURRENT-{variant}",
            priors=(other_contractor,),
        )

        # Compound failure. Wrong rate, short evidence and no documents.
        add(
            "compound",
            line=_line(f"compound{suffix}", qty, rate + delta_rate, day=day),
            verified=qty - delta_qty,
            refs=(),
            rules={"R001", "R002", "R007"},
            outcome="unverified",
        )

        # Quantity overage on top of a cap.
        add(
            "quantity-and-cap",
            contract=_contract(rate, cap=qty - Decimal(5)),
            line=_line(f"qty-cap{suffix}", qty, rate, day=day),
            verified=qty - delta_qty,
            rules={"R002", "R008"},
            outcome="variance",
        )

        # Verified quantity is zero. Nothing can be supported.
        add(
            "zero-verified",
            line=_line(f"zero{suffix}", qty, rate, day=day),
            verified=Decimal(0),
            rules={"R002"},
            outcome="unverified",
        )

        # More attested work than invoiced. Support is capped at the
        # invoice, and nothing is flagged.
        add(
            "verified-exceeds",
            line=_line(f"over-attested{suffix}", qty, rate, day=day),
            verified=qty + delta_qty,
        )

        # A missing work code has no approved rate. It must stay
        # unverified instead of binding to the first rate line.
        add(
            "no-work-code",
            line=_line(f"no-code{suffix}", qty, rate, day=day, work_code=None),
            verified=qty,
            rules={"R006"},
            outcome="unverified",
        )

        # The matching rate line is the second one. Position must not win.
        multi = ContractVersionInput(
            id="cv-multi",
            status="approved",
            effective_from=date(2026, 1, 1),
            effective_to=None,
            currency="USD",
            rate_lines=[
                {"work_code": WORK_CODE, "unit": "hour", "rate": rate},
                {"work_code": "HAUL", "unit": "hour", "rate": rate - 10},
            ],
        )
        multi_line = InvoiceLineInput(
            line_id=f"line-multi{suffix}",
            quantity=qty,
            unit="hour",
            unit_price=rate - 10,
            service_date=date(2026, 10, day),
            work_code="HAUL",
            work_reference=ref,
        )
        add(
            "multi-rate",
            contract=multi,
            line=multi_line,
            verified=qty,
        )

        # Duplicate reference and a rate overage together.
        add(
            "duplicate-and-rate",
            line=_line(f"dup-rate{suffix}", qty, rate + delta_rate, day=day),
            verified=qty,
            rules={"R001", "R003"},
            outcome="unverified",
            duplicate_invoice=True,
        )

        # Candidate duplicate with no supporting documents.
        candidate_prior = _fingerprint(
            f"prior-cand{suffix}", f"CAND-{variant}", qty, rate, day
        )
        add(
            "candidate-and-missing",
            line=_line(f"cand{suffix}", qty, rate, day=day),
            verified=qty,
            refs=(),
            rules={"R003", "R007"},
            outcome="unverified",
            priors=(candidate_prior,),
            expects_candidate=True,
        )

        # Out of window and rate overage together.
        add(
            "out-of-window-rate",
            line=_line(f"window-rate{suffix}", qty, rate + delta_rate, day=day),
            verified=qty,
            rules={"R001", "R004"},
            outcome="unverified",
            service_out_of_contract=True,
        )

        # Fractional quantities and rates stay exact decimals.
        fractional_rate = Decimal("240.50")
        fractional_qty = Decimal("12.5")
        add(
            "fractional-clean",
            contract=_contract(fractional_rate),
            line=_line(f"fractional{suffix}", fractional_qty, fractional_rate, day=day),
            verified=fractional_qty,
        )

        # Large amounts must not drift through float.
        large_qty = Decimal(1000000)
        add(
            "large-clean",
            line=_line(f"large{suffix}", large_qty, rate, day=day),
            verified=large_qty,
        )

    # One hand computed golden case, the documented demonstration numbers.
    # 160 h invoiced at 250 is 40000. 145 h attested at the contract rate of
    # 240 is 34800. The variance is 5200, made of 15 h at 240 plus 160 h at
    # the 10 dollar rate excess.
    out.append(
        Scenario(
            key="golden-quantity-and-rate",
            template="golden",
            contract_version=_contract(Decimal(240)),
            invoice_line=_line("golden", Decimal(160), Decimal(250)),
            verified_qty=Decimal(145),
            evidence_work_refs=("SHIFT-GOLDEN",),
            supplier_invoice_no="INV-GOLDEN",
            expected_rules=frozenset({"R001", "R002"}),
            expected_outcome="variance",
            expected_amounts={
                "invoiced_amount": "40000.00",
                "supported_amount": "34800.00",
                "unverified_amount": "0.00",
                "quantified_variance": "5200.00",
            },
            note="Documented demonstration fixture",
        )
    )
    return out
