# ADR-004 Patterns borrowed from AEHML and Sentinel Zero

Date 2026-12-08. Status accepted. Owner Nexus Agronomics. Scope assurance core and API.

## Context

Two existing implementations were reviewed as source material, not just their documentation.

- AEHML in NetOne, at `NetOne/Econet/econet-compliance-poc/src/domain/decision/kernel.ts`. It is a typed decision contract of 63 lines, with evidence quality, uncertainty levels, typed rejection reasons and a decision envelope. The file read contains interfaces, not an engine.
- BirthPlace Sentinel Zero, at `BirthPlace/sentinel-zero`. It is a working Python security testing system with an event bus, an invariant tester, a validation engine, agents and tests.

The question was which patterns improve MineAssure and which should be left behind.

## Decision

Adopt four patterns, reject two.

### Adopted

1. **Validation ladder.** A rule hit is a candidate, not a proof. From `validation_engine.py`, findings gain a status ladder, candidate, requires evidence, validated, confirmed, likely false positive. Implemented as `ValidationStatus` and `FindingValidation` in the assurance core.
2. **Differential proof.** From the baseline, controlled mutation, differential analysis flow. A validated or confirmed finding must carry a baseline amount, a contested amount and their difference, and the difference must equal contested minus baseline. This is what turns an alert into evidence.
3. **Remediation on every invariant.** From `SecurityInvariant`, which carries a remediation field. Findings gain `remediation`, and invariant I16 requires it for high and blocking severity.
4. **Decision envelope fields.** From AEHML `DecisionEvaluation`, model version, scenario version, evaluated at, supporting evidence and uncertainty ranges belong with a decision. MineAssure already stores the run input hash and rule set version. Evidence quality and uncertainty remain planned.

### Rejected

1. **The scalar confidence score.** `ConfidenceScore` averages repeatability, data sensitivity and auth bypass into one number and labels it VALID_BUG above 0.8. The inputs are subjective and the average hides which one failed. MineAssure keeps explicit evidence states and a differential amount instead of false precision.
2. **Agent framing inside the assurance core.** Sentinel Zero decouples agents with an event bus, which is right for an offensive testing pipeline. The assurance core is deterministic, so its stages are pure functions, not agents. The event bus pattern is still useful for the API audit backbone and is deferred.

## Consequences

- The assurance core now has 27 node classes and 16 invariants, version 0.3.0.
- A finding can no longer be confirmed without an earlier validation, a signature and an independent validator.
- The conformance suite grows to 35 tests.
- The API does not yet expose the ladder. That is a later migration and screen.
- Evidence quality and uncertainty are recorded as planned, not built.

## Follow-ups

1. Add evidence quality and uncertainty to the line result and export envelope.
2. Close the finding classification into a typed enumeration, borrowing AEHML `RejectionReason`.
3. Consider one append only domain event stream for the API audit backbone.
