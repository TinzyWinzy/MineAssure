# The assurance core

An executable specification of the MineAssure assurance method. It is a dependency free Python package at `packages/mineassure-assurance` and it is already extracted as a standalone SDK.

## What it contains

| Module | Responsibility |
| --- | --- |
| `primitives.py` | Exact `Money`, `Rate`, `Quantity` and half open `DateInterval`. Currency and unit mismatches raise, they never convert silently. |
| `entities.py` | 27 typed ontology nodes, from contract versions and attested work records to approvals, reversals, finding validations, exports, audit events and disputes. |
| `graph.py` | An append only, typed graph. A fact is never edited in place. |
| `invariants.py` | Sixteen machine checked invariants, I1 to I16. |
| `verify.py` | Deterministic verification. Violations are ordered by invariant, subject and message. |
| `snapshot.py` | Type driven JSON snapshots of a graph. |
| `document.py` | Generates the machine readable ontology from the Python types. |
| `cli.py` | `check` a snapshot and `export-ontology`. |

## Run it

From `packages/mineassure-assurance` with the API virtual environment available.

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
python -m mineassure_assurance.cli export-ontology ..\..\docs\assurance\ontology.json
python -m mineassure_assurance.cli check snapshot.json --as-of 2026-03-01T00:00:00+00:00
```

The CLI exit codes are part of the contract. 0 means no blocking violation, 1 means a blocking violation and 2 means the snapshot could not be read.

## The invariants

| Code | Invariant | Why it matters |
| --- | --- | --- |
| I1 | Exactly one approved rate applies to each invoice line. | Ambiguous entitlement cannot be defended. |
| I2 | Allocated evidence never exceeds attested work. | The same work cannot pay twice. |
| I3 | One work record does not support the same line twice. | Duplicate claims are caught structurally, not by a warning. |
| I4 | Supported amounts stay inside the claim and its evidence. | Support cannot be inflated above what was claimed or proven. |
| I5 | Approval stays within support, delegation and authority. | A decision cannot exceed the evidence or the approver's mandate. |
| I6 | The approver is independent of preparation, attestation and contract approval. | Separation of duties is enforced, not documented. |
| I7 | A decision references the current run, not a superseded one. | New evidence cannot silently invalidate an old approval. |
| I8 | An export reproduces an approved snapshot and nothing else. | The paid number equals the decided number. |
| I9 | Every decision and export has an append only audit record. | The history is complete. |
| I10 | Findings classify facts and never accuse a person of fraud. | The system produces evidence, not verdicts about people. |
| I11 | No amount in the graph is negative. | Amount arithmetic has one sign convention. |
| I12 | One currency flows through a contract, invoice, decision and export. | No mixed currency chain. |
| I13 | No fact is recorded after the verification instant. | Verification is reproducible as of a point in time. |
| I14 | A reversal is bounded by the original approval and independent authority. | A correction cannot exceed what it corrects or be decided by the original approver. |
| I15 | A finding is validated by an independent actor with a differential proof. | A rule hit is never confused with a proven exception. |
| I16 | Every high severity finding states a remediation. | A finding tells the reviewer what to do next. |

## Design rules

1. A claim is never promoted to a fact. Invoiced, supported, unverified and approved are distinct states.
2. Absence is not zero. Missing evidence yields unverified, never a default.
3. Every amount has a path to a contract term, a work record, an invoice line and a human decision.
4. Relationships that carry money or authority are nodes, not attributes.
5. The invariant set is the contract. Any implementation that claims to perform this method must satisfy it.

## Relation to the research ontology

`docs/research/ontology-graphs.md` describes the domain in human terms. This package is the machine version of Graph 1. The JSON document in this directory is generated from the code, so the diagram and the implementation cannot drift without a failing test.

## What it is not

It is not the web application, a database schema or a legal opinion. It is the mathematical and structural core that the application, an SDK licensee or an auditor can all verify against.
