# Requirements and verification traceability

This matrix links the source PRD IDs to code boundaries and evidence locations. A test file's existence is not a passing result; actual executed commands and results are recorded in `implementation-status.md`.

| Requirement / golden case | Implementation boundary | Evidence / residual gate |
| --- | --- | --- |
| FR-01 / F: tenant/site/RBAC/IDOR | `app/auth.py`, scoped API queries, `app/db.py` tenant GUCs, migration `0011` RLS policies | Backend integration/security suite; database RLS implemented and verified (8 tests); production identity still required. |
| FR-02 / D,E: effective approved versions | Contract API, `app/engine.py` | Contract revision API/history, stale approval target and version/date/draft tests; unsupported pricing exceptions stay outside pilot. |
| FR-03: ingestion and validation | Staged CSV/XLSX processing, mapping, preview, validation, commit and original/processed/error downloads; audited purge of original bytes | API and browser file-workflow tests plus purge/lineage tests; malware scanning and durable large-file ingestion remain outstanding. |
| FR-04 / H: invoice/work duplicates | Invoice identity, reconciliation matching, suspected duplicate candidate in `app/engine.py` and persisted snapshot provenance | Exact reference rejection, allocation conflict and duplicate line tests plus suspected duplicate candidate tests at engine, persistence and assurance invariant I17 level. Customer tolerance policy and measured false positive assessment remain. |
| FR-05: operational support | Work records, attestation and allocations | Unattested/missing evidence tests; independently trusted real sources require customer agreement. |
| FR-06 / A,B,C: explainable reconciliation | Decimal engine, immutable run/results | Golden and allocation tests; actual run/snapshot behavior must be verified by API tests. |
| FR-07: case review | Cases/comments and audit events | Authorized comments/review tests; full dispute/escalation/reversal lifecycle may be partial. |
| FR-08 / F: human approval | Current run, distinct approver, monetary checks | Stale/self/wrong-role/unverified approval tests. |
| FR-09 / G: approved-cost export | Persisted decision and export snapshot | Partial/repeated/export hash tests. |
| FR-10: dashboard | Current run aggregation and scoped detail | UI/API reconciliation checks; no recovery/savings claims. |
| FR-11: document/evidence pack | Source snapshots/hash | Binary previews, private signed downloads and full review bundle remain a release gate. |
| FR-12: integration | Versioned API, approved CSV | External connectors deliberately absent. |
| PRD v1 section 5: Contract Change Request | `app/routers/governance.py`, `change_requests` migration 0014 | Distinct approval and implemented transition creating a new approved version are tested in `test_governance.py`. Notification delivery remains future work. |
| PRD v1 section 5: Clarification Request | `app/routers/governance.py`, `clarification_requests` migration 0014 | Distinct assignment, responder only response and distinct resolution are tested. A clarification changes no baseline. |
| PRD v1 section 6: Statutory Instrument register | `app/routers/governance.py`, `statutory_instruments` migration 0014 | Source provenance, verification state, amendment linkage and human applicability rationale are tested. No corpus is ingested and no legal conclusion is produced. |
| PRD v1 section 6: Regulatory obligations | `app/routers/governance.py`, `regulatory_obligations` migration 0014 | Evidence status mapping and amendment impact flagging are tested. There is deliberately no compliant status. |
| PRD v1 sections 4.1 and 4.2: Work packages and field provenance | `app/routers/work_packages.py`, `work_packages` and `work_records` migration 0015 | Planned versus attested progress, package and GPS guards and derived evidence quality are tested in `test_work_packages.py`. Planned quantity does not price invoices. |
| PRD v1 section 4.4: Payment assurance report | `app/routers/payment_assurance.py` and `app/routers/outcomes.py` | Assessment statuses, derived dispositions, reversal separation, unassessed line coverage and filter before pagination are tested in `test_payment_assurance.py`. |
| PRD v1 section 4.5: Executive dashboard measures | Dashboard endpoint in `app/routers/persistence.py` and Overview screen | Currency grouped totals, coverage, payment adjustments, reversed amounts, trends and not tracked confirmed or recovery measures are tested with the payment assurance suite. |
| PRD v1 sections 2 and 4.1: Governed units, lifecycle and pricing policies | `app/units.py`, `app/evidence_categories.py`, engine policy handling and migration 0016 | Explicit minimum, inclusive and exclusive tax decomposition, suspended lifecycle exclusion, separate standby work code, new governed units and invalid pricing guards are tested in `test_engine.py` and `test_pricing_policy.py`. |
| PRD v1 sections 5 and 7: Governance attachments, notifications, approval policy and export | Governance attachment, notification and policy routes in migration 0017 | Quarantine refusal without storage, digest verified download, recipient scoped notifications, senior threshold approval and JSON or CSV export are tested in `test_governance_files.py`. |
| NFR: resilience/performance/accessibility | Compose, backup script, frontend | 138 PostgreSQL tests, 5 browser finance/admin/mobile/file/CRUD journeys, WCAG A/AA smoke checks, 1,000 persisted lines in 11.8475 s and native 26-table restore; customer SLA and production recovery remain open. |

Durable reconciliation is implemented in app/worker.py with lease/retry/replay/authorization tests and a concurrent SKIP LOCKED claim test. Native start/stop/verify scripts are the active local workflow. See implementation-status.md for executed evidence and remaining master-build requirements. This development verification is not an independent production certification.

CRUD and associations: app/routers/records.py and RecordPanel.tsx provide draft editing/deletion with revision checks, protected historical sources and related-record navigation. Outcome reports expose mathematical formula steps and input/decision provenance in app/routers/outcomes.py and OutcomePanel.tsx.
