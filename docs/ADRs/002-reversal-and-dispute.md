# ADR-002 Reversal, dispute and override semantics

Date 2026-12-07. Status accepted for the backend slice, UI pending. Owner Nexus Agronomics. Scope MineAssure API and assurance core.

## Context

Approvals are immutable. Exports are final. The current API blocks a rerun after a decision and blocks further decisions after an export, with the message that an audited reversal is required. No reversal workflow exists. Cases support comments and a finding link, but not appeal, override or reversal. A mine cannot correct a mistaken approval, a disputed line or a contractor appeal without changing history by hand.

## Decision

A reversal is an append only decision, never an edit.

1. The original approval, export batch and audit events are never modified or deleted.
2. A reversal is a new record that references the original approval, states a reason, an amount and an authority, and is signed.
3. The net approved amount for a line is the sum of active approvals minus active reversals. It is never negative.
4. A reversal requires a distinct actor from the original approver, the invoice preparer and the work attester.
5. A reversal requires finance authority within the actor delegation limit.
6. If the original approval is inside a finalized export, the reversal produces a compensating export batch with a negative line. The original batch stays valid and unchanged.
7. Consumed evidence allocations stay consumed. A reversal does not silently release them. Re-approval requires a new reconciliation run with fresh evidence.
8. The invoice status is recomputed from the net approved amount, never set by hand.
9. Every reversal request and decision emits an audit event with the original approval id, the amount and the reason.
10. A dispute or appeal is a case that may reference a reversal. A case state never changes a monetary amount by itself.

## State model

| Object | State | Allowed transition |
| --- | --- | --- |
| Approval | active | reversed by a reversal record |
| Reversal | requested | approved or rejected by a distinct finance actor |
| Reversal | approved | compensates the net approved amount |
| Export batch | final | compensated by a new batch, never edited |
| Invoice | approved | reopened when net approved becomes zero and a new run exists |
| Case | open | investigating, disputed, resolved, escalated, closed |

## Rejection rules

- Reversal of a rejected approval.
- Reversal amount above the original approved amount.
- Reversal by the original approver, the preparer or an attester.
- Reversal without a reason or without a signature.
- Reversal that would make the net approved amount negative.
- Second active reversal for the same approval.

## Consequences

- The ledger is additive and auditable. A reader can reconstruct the net amount from the approval and reversal records.
- The export history contains compensating entries rather than erased ones, which is what an auditor expects.
- The UI needs a reversal panel, a net amount column and a case link. That is a later slice.
- The assurance ontology gains Reversal and Adjustment nodes and an invariant, net approved is nonnegative and bounded by the original approval.

## Test plan

1. Reversal by the original approver is denied.
2. Reversal above the original amount is denied.
3. A valid reversal produces a net approved amount of zero and a compensating export line when the original was exported.
4. The original export hash and lines are unchanged after reversal.
5. Allocations remain consumed and a new run is required to re-approve.
6. Invoice status is recomputed, not set by request.
7. Audit events exist for request and decision, with the original approval id.
8. Concurrent reversal requests cannot both become active.

## Open questions

- Dual control. Resolved for the pilot. One finance actor may request and decide a reversal, guarded by `REVERSAL_REQUIRES_DUAL_CONTROL`. The original approver, the preparer and the attester remain excluded. A customer can require two-person control by enabling the flag.
- Whether the compensating export line is negative or a positive adjustment in a separate adjustment category.
- Whether a contractor dispute can freeze an invoice automatically.
- Which reversal reasons are a closed list and which are free text.

These need a customer finance owner before the workflow is used on real money.
