# POC detection baseline, plugging in a company invoice

Date 2026-12-13. Owner Nexus Agronomics. Status, measured engine baseline, synthetic only. Corpus at `apps/api/app/poc_corpus.py`, harness at `apps/api/app/poc_eval.py`, runner at `scripts/score-corpus.py`, machine report at `docs/research/poc-corpus-report.json`.

## Question

When a company invoice is plugged in, does MineAssure pick up the discrepancies, and does it avoid inventing ones that are not there.

## Answer, measured

Yes for the deterministic assurance engine, over a labeled synthetic corpus of **88 scenarios** drawn from 29 templates across 3 seeded variants. Every declared discrepancy in all seven rule codes was detected, and nothing was flagged on clean or legitimate scenarios.

| Rule | Meaning | Expected | Found | TP | FP | FN | Precision | Recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R001 | Invoiced rate differs from contract rate | 16 | 16 | 16 | 0 | 0 | 1.0 | 1.0 |
| R002 | Invoiced quantity exceeds attested quantity | 13 | 13 | 13 | 0 | 0 | 1.0 | 1.0 |
| R003 | Duplicate or suspected duplicate | 18 | 18 | 18 | 0 | 0 | 1.0 | 1.0 |
| R004 | Service outside the contract window | 6 | 6 | 6 | 0 | 0 | 1.0 | 1.0 |
| R006 | No approved matching rate for code and unit | 15 | 15 | 15 | 0 | 0 | 1.0 | 1.0 |
| R007 | Missing supporting evidence | 9 | 9 | 9 | 0 | 0 | 1.0 | 1.0 |
| R008 | Quantity above the contract cap | 6 | 6 | 6 | 0 | 0 | 1.0 | 1.0 |

Also measured, 9 of 9 suspected duplicate candidates found with no false candidate, 88 of 88 amount outcomes classified correctly as supported, variance or unverified, zero amount conservation violations, and the hand computed golden case reproduced exactly at 40000 invoiced, 34800 supported and 5200 variance.

## One engine behaviour corrected by the corpus

The corpus construction exposed that `find_rate_line` treated a missing work code as a wildcard, binding such a line to the first contract rate line. In a financial system that is a false-support path, because an invoice line without a code would inherit an arbitrary rate. It now returns no rate line, the line stays unverified under R006, and `test_missing_work_code_cannot_bind_an_arbitrary_rate` records it. No evidence exists that a real invoice hit this, and none is claimed.

## What the corpus contains

Each template states an intent and the labels that intent implies.

- Clean and legitimate cases that must produce nothing. Full evidence, partial but fully attested quantity, more attested work than invoiced, split billing with different quantity, same fingerprint under another contractor, fractional decimals, million-unit quantities, and a two-rate-line contract where the second line matches.
- Single discrepancies. Rate above and below contract, quantity over attested, missing evidence, no contract, unit mismatch, non-USD contract, draft contract, outside window, cap exceeded, duplicate invoice reference, duplicate work reference, fingerprint candidate, rekeyed reference candidate, zero attested quantity.
- Compound cases. Rate and quantity and missing evidence together, quantity overage with a cap, duplicate with a rate overage, candidate with missing evidence, outside window with a rate overage.

The generator is seeded, so a reviewer regenerates the same corpus. Jittered rates and quantities are redrawn per variant so the labels do not depend on one magic number.

## How to reproduce

```powershell
apps\api\.venv\Scripts\python.exe scripts\score-corpus.py
```

Exit code 0 means every label matched. Any miss, false finding, candidate error, amount violation or outcome mismatch prints the offending scenario and exits 1. The same gate runs in `tests/test_poc_eval.py`, so a regression fails the suite.

## What this proves and what it does not

It proves the reconciliation engine detects the discrepancy classes it models, classifies the amount outcome, conserves amounts, and does not fire on the legitimate variations in the corpus. That is the core of picking up discrepancies on a plugged-in invoice.

It does not prove extraction. A company invoice arrives as a PDF or spreadsheet, and turning it into validated lines is the ingestion path, which has its own tests for CSV and XLSX mapping, validation and atomic commit. It does not prove the persisted end-to-end path for these 88 scenarios, which is covered separately by the API suite. It does not prove performance at volume, OCR quality on scanned documents, or behaviour on real customer data. Those are named gaps, not implied certifications.

## Next

1. Run a redacted customer invoice batch in shadow mode and record candidate count, confirmed count and false positive count after AP investigation, which is the measurement already defined in the tenfold research record.
2. Use the public invoice against purchase order dataset to evaluate the document extraction step, not the assurance engine.
3. Extend the corpus through the persisted API path so the same labels exercise allocation, locking and approval blocking.

## Persisted path, 14 December 2026

The engine corpus runs on pure functions. A separate suite, `apps/api/tests/test_persisted_corpus.py`, runs the same discrepancy classes through the database-backed API, where evidence allocation, row locking, contract version selection and the approval gate live.

- Seven table-driven cases, clean, rate overage, quantity overage, missing evidence, unattested evidence, cap exceeded and out of window. Each asserts the exact finding set, the exact supported, unverified and variance amounts, and whether a finance approval is permitted or blocked.
- One three-row invoice CSV through stage, map, validate, atomic commit and reconcile, with a clean row, a rate overage and a quantity overage, each asserted on the persisted result.

The persisted path corrected two hand labels from the pure corpus. Missing or unattested evidence also raises R002, because verified quantity is zero against a positive invoice. An out-of-window line with no effective contract version also raises R006, because no approved rate can be selected. Both are correct engine behaviour, and the labels now record the persisted inputs rather than the engine-only ones.

Result, 8 of 8 persisted cases pass.
