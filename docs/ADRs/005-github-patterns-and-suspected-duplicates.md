# ADR-005 GitHub patterns and suspected duplicate candidates

Date 2026-12-11. Status accepted. Owner Nexus Agronomics. Scope assurance engine, persisted reconciliation and assurance core. Research record at docs/research/github-patterns-10x-blueprint.md.

## Context

The requirements matrix records one open duplicate gate. Exact supplier references are rejected at invoice creation. Exact work references are controlled through allocation. Nothing flags a materially similar invoice line under a different reference, even though PRD rule R003 requires materially similar fingerprints to be flagged as candidates. The same research pass checked the most popular GitHub skill collections by star count through the GitHub API and the product repositories whose mechanisms map to this gap.

## Decision

Adopt the suspected duplicate candidate and reject the surrounding overreach.

### Adopted

1. **Fingerprint candidate under R003.** A prior invoice line for the same contractor, site and organisation matches when work code, unit, quantity, unit price and service date are all equal under a different invoice identity.
2. **Normalised reference candidate under R003.** A prior invoice for the same contractor and work code matches when the supplier reference is equal after removing case, separators and leading zeroes.
3. **Candidate carries no amount.** The finding has high severity, states the prior invoice and the basis, creates a case through the existing finding path and changes no supported, unverified or variance amount.
4. **Invariant I17.** The assurance core rejects a suspected duplicate candidate that carries a quantified amount or lacks remediation.

### Rejected

1. **Automatic rejection.** Legitimate split billing can share a date and rate. PRD rule R003 says flag the candidate and do not auto reject.
2. **A similarity score.** A single number hides which field matched. The finding states one basis so an investigator can falsify it quickly.
3. **A quantified candidate amount.** A candidate is not a saving and not a loss. Amounts stay single counted under the existing financial semantics.
4. **Date and amount tolerances.** No tolerance was invented in code. Tolerance policy needs customer false positive evidence first.

## Consequences

- Persisted runs use rule set pilot-1.2 and store the suspected invoice identity and basis in the line snapshot.
- The development preview endpoint accepts the same candidate object as persisted reconciliation.
- Assurance package version moves to 0.4.0 and the generated ontology gains invariant I17.
- Customer fuzzy match policy, tolerance thresholds and false positive rates remain open gates under FR-04.

## Follow-ups

1. Generate the TypeScript client from OpenAPI as already approved in ADR-003. Refresh the checked in schema first, because exporting it in this change showed the document predates the dispute and unit endpoints.
2. Add generated input search for fingerprint matching after a customer policy fixes the match fields.
3. Extend browser coverage so an investigator sees the candidate finding and the case it opens.
4. Measure candidate precision in shadow mode on a redacted customer batch before any tolerance is configured.
