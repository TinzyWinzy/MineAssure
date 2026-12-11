# Assurance conformance specification

Version 0.4.0. Status draft. This document defines what it means for an implementation to conform to the MineAssure assurance method. It is the basis of a certification program, not a legal agreement.

## Principle

Conformance is behavioral, not architectural. An implementation may use any language, database or interface. It conforms when the facts it produces satisfy the invariant set over the portable graph format.

## Conformance levels

| Level | Name | Required invariants | Meaning |
| --- | --- | --- | --- |
| 1 | Core assurance | I1, I2, I3, I4, I11, I12 | Entitlement, evidence conservation and support bounds are correct. |
| 2 | Authority | I5, I6, I9, I10, I15, I16, I17 | Decisions stay inside delegation, independence, validation and audit rules. A suspected duplicate stays a candidate with no quantified amount. |
| 3 | Decision integrity | I7, I8, I13, I14 | Decisions are current, exports are immutable, reversals are bounded and verification is time bounded. |
| 4 | Full method | I1 to I17 | All levels together. |

An implementation claims a level only when it passes every invariant in that level and all lower levels.

## Required behaviors

1. Exact decimal arithmetic for money, rates and quantities. No binary floating point on a monetary path.
2. Effective dated rate resolution. The rate is selected for the service period, never for the import date.
3. Independent attestation. The person who imports work cannot attest the same work.
4. Allocation conservation. The sum of allocations against a work record never exceeds its attested quantity.
5. Frozen evaluation. A result references the input snapshot hash and rule set version that produced it.
6. Scoped delegation. An approval references a delegation with a user, site, role, limit and validity interval.
7. Immutable export. The exported amount equals the approved amount and the export carries a content hash and a signature.
8. Append only audit. Every approval and export has at least one audit event with an after hash.
9. Non accusatory findings. A finding classifies a fact and never names a person as fraudulent.
10. Portable snapshots. The implementation can export a graph that the reference verifier can read.
11. Candidate findings. A suspected duplicate is flagged for investigation and carries no quantified amount until independent validation supports one.

## The reference harness

The conformance suite lives at `packages/mineassure-assurance/tests/test_ontology.py`. It contains a baseline graph that satisfies every invariant, one targeted mutation per invariant, a generated conservation property and a snapshot round trip.

To test an implementation, export its graph to the snapshot format and run.

```powershell
python -m mineassure_assurance.cli check snapshot.json --as-of 2026-03-01T00:00:00+00:00
```

Exit code 0 means no blocking violation. Exit code 1 means a blocking violation. Exit code 2 means the snapshot could not be read.

## What conformance does not prove

Conformance does not prove security, data protection, availability, performance, usability or legal compliance. It does not prove that a contract interpretation is correct. It proves that the assurance arithmetic and control structure are internally sound for the facts supplied.

## Certification

A certification statement records the implementation name and version, the conformance level, the verifier version, the snapshot set hash and the date. The certification mark is licensed separately and may be withdrawn if a later verifier version finds a violation on the same level.

## Governance

The invariant set is versioned. Adding an invariant increments the minor version. Changing an existing invariant increments the major version. An implementation certifies against a named version, not against the specification in general.
