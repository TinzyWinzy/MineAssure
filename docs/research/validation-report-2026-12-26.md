# MineAssure Technical Validation & Hardening Report

Date: 26 December 2026. Owner: Nexus Agronomics.

> All South Australian drilling benchmark figures below are **controlled synthetic test scenarios** (not genuine contractor invoices, actual financial losses, recovered savings, or paying customer deployments).

## 1. Root-Cause Analysis (Phase One Defects)

| Defect | Root Cause Verified in Code | Fix Implemented | Status |
| --- | --- | --- | --- |
| **P0-001** HTTP 500 after successful writes (`POST /contracts`, `/contracts/{id}/approve`, `/evidence/{id}/attest`) | `SessionLocal` used SQLAlchemy default `expire_on_commit=True`, triggering post-commit lazy `SELECT` refreshes after `db.commit()` (vulnerable on pooled/serverless PostgreSQL). Additionally, `clear_tenant_context()` silently swallowed failed `RESET` calls without rolling back or invalidating tainted connections. | Set `expire_on_commit=False` in [db.py](file:///c:/Users/USER/Documents/Altar/MineAssure/apps/api/app/db.py); harden `clear_tenant_context()` with rollback + `db.invalidate()`; snapshot response payloads before `db.commit()`; add `idempotency_records` (same key + equivalent payload returns cached response, different payload returns `409`) and `outbox_events` transactional outbox on contract/evidence/invoice mutations. | **IMPLEMENTED AND TESTED** |
| **P0-002** Missing evidence & overlapping financial warnings (`TEST13`: `R002` + `R007`) | When evidence was missing (`not evidence_work_refs`), `engine.py` emitted `R002` with `quantified_amount = (invoiced_qty - 0) * contract_rate` (USD 23,850), creating double-counting risk alongside `R007` and `unverified_amount`. | Added explicit `evidence_status` (`quantity_unknown`, `explicitly_zero`, `partially_verified`, `fully_verified`, `disputed`, `expired_or_invalidated`) on `LineReconciliation`, `reconciliation_line_results`, and run snapshots. When `evidence_status == "quantity_unknown"`, `R002` is emitted with `quantified_amount: None` and neutral unknown-quantity wording. Fixed `minimum_applied` + `cap_hours` ordering bug and only suppress `R002` when minimum covers invoiced quantity. | **IMPLEMENTED AND TESTED** |
| **P1-003** Hardcoded `"Equipment hire"` descriptions on `DRILL` / `metre` lines | Frontend fallbacks remained in `Tables.tsx`, `InvoiceDetail.tsx`, and `RecordPanel.tsx`; OpenAPI still published `"default": "Equipment hire"`. | Added [work_types.py](file:///c:/Users/USER/Documents/Altar/MineAssure/apps/api/app/work_types.py) catalog covering exploration drilling, RC drilling, diamond drilling, equipment hire, excavation, material haulage, waste stripping, geological field services, sampling, surveying, plus tenant overrides (`work_type_configs`) and neutral fallback. Explicit descriptions are always preserved; historical approved decisions are never silently rewritten. | **IMPLEMENTED AND TESTED** |

### Additional Security & Audit Hardening Fixed
- **OIDC lockout (`auth.py:84`)**: `get_current_user()` previously rejected all bearer tokens with `503` when `ALLOW_DEMO_LOGIN=false`, locking out OIDC users in production. Now permits tokens when either `dev_login_enabled()` or `oidc_enabled()`.
- **OIDC hardening (`oidc.py`, `routers/auth.py`)**: Require `email_verified is True`, case-insensitive email match, allowlisted asymmetric JWK algorithms matching `kty`, domain-separated state key derivation.
- **Request limits & rate limiter (`main.py`)**: Guard `int(content_length)` against malformed headers (400), raise body cap to 6 MiB on `/attachments` routes (fixing blocked 2–5 MiB governance uploads), evict stale `_rate_buckets`, expand production RLS startup guard beyond `invoices` to 13 core/governance tables.
- **Governance SoD (`governance.py`)**: Fixed dead check so an approver cannot also implement their own approved change request; added storage cleanup on DB rollback during attachment upload.
- **Storage & Worker**: Fixed `S3Storage._key` backslash escape bug; added grant `id` to `worker.py` `actor._memberships`.

## 2. Database Migration (`0019_enterprise_assurance.py`)

Strictly additive, backward-compatible migration (`0018 -> 0019`), verified with `alembic upgrade head` and `alembic check` (`No new upgrade operations detected.`):
- New RLS-protected tables: `idempotency_records`, `outbox_events`, `work_type_configs`, `projects`, `exploration_programmes`, `geological_targets`, `drillholes`, `value_outcomes`, `ic_reports`, `tenant_entitlements`, `webhook_subscriptions`.
- Additive nullable columns: `reconciliation_line_results.evidence_status`, `work_records.{drillhole_id, programme_id, evidence_version, evidence_expires_at}`, `invoice_lines.{drillhole_id, programme_id, external_record_id}`, `work_packages.{programme_id, external_id}`.
- Full `downgrade()` implemented for rollback safety.

## 3. Capabilities Status Matrix

| Capability | Status |
| --- | --- |
| P0-001 Idempotency, transactional outbox, post-commit stability | **IMPLEMENTED AND TESTED** |
| P0-002 Evidence completeness states & non-double-counted `R002`/`R007` | **IMPLEMENTED AND TESTED** |
| P1-003 Work-code/contract-aware descriptions + `work_type_configs` | **IMPLEMENTED AND TESTED** |
| Decision History & Snapshot Reconstruction (JSON + HTML report) | **IMPLEMENTED AND TESTED** |
| What Changed Assessment Comparison (separates assessment vs approval deltas) | **IMPLEMENTED AND TESTED** |
| Executive Expenditure Assurance Dashboard + What Requires Attention | **IMPLEMENTED AND TESTED** |
| Contractor Performance Intelligence (neutral labels + denominators) | **IMPLEMENTED AND TESTED** |
| Exploration Programme Cost Traceability (planned/max/actual/accepted m) | **IMPLEMENTED AND TESTED** |
| Evidence-Based What-If Scenario Analysis (read-only + watermarked) | **IMPLEMENTED AND TESTED** |
| Commercial Value / Verified ROI Ledger (dual-control confirmation) | **IMPLEMENTED AND TESTED** |
| Frozen Investment Committee Reports (SHA-256 + JSON/HTML export) | **IMPLEMENTED AND TESTED** |
| Licensing Entitlements & Read-Only-On-Expiry Policy | **IMPLEMENTED AND TESTED** |
| External Interoperability (HTTPS webhooks + synthetic sandbox payloads) | **IMPLEMENTED AND TESTED** |
| Synthetic SA 16-Drillhole Benchmark Seed & Demo Control | **IMPLEMENTED AND TESTED** |
| Web UI: `DecisionHistory`, `ExecutiveDashboard`, `Intelligence` screens | **IMPLEMENTED AND TESTED (build/lint/format)**; manual browser walkthrough not executed in this turn |
| Real PDF generation for IC reports (currently printable HTML + JSON) | **PARTIALLY IMPLEMENTED** |
| Live outbound webhook dispatcher worker | **PARTIALLY IMPLEMENTED** (subscriptions stored; delivery worker pending) |
| Web UI OIDC sign-in button & callback flow | **PARTIALLY IMPLEMENTED** (backend ready; UI still uses dev-login form) |
| Customer IdP validation, hosted CI billing, off-site backups, external monitoring, pen-test | **BLOCKED** (external customer/infrastructure gates) |

## 4. Verified South Australian Drilling Benchmark Results (Synthetic)

Fixture: `apps/api/app/benchmarks/sa_drilling.py` (16 drillholes, 2,434 m aggregate depth, USD 150.00/m, 6 introduced discrepancies summing to USD 8,500.00, TEST13 = 159 m / USD 23,850.00).

| Metric | Round 1 | Round 2 (post TEST13) | Expected |
| --- | ---: | ---: | ---: |
| Invoiced | USD 373,600.00 | USD 373,600.00 | Match |
| Supported | USD 341,250.00 | USD 365,100.00 | Match |
| Unverified | USD 23,850.00 | USD 0.00 | Match |
| Quantified variance | USD 8,500.00 | USD 8,500.00 | Match |
| Approved | — | USD 365,100.00 (10 full, 6 partial) | Match |
| What Changed | — | 1 changed (`TEST13`), 15 unchanged, +USD 23,850 supported, -USD 23,850 unverified, USD 0 variance delta | Match |

## 5. Remaining Hygiene & Pre-Release Actions

- Add untracked commercial/partner files (`MineAssure_LYNAI_Full_Conversation_Record.pdf`, `MineAssure_Product_Requirements_Document_v1.pdf`, `docs/pitch/xuance-*`, `docs/research/xuance-deal-design-2026-12-25.md`) to `.gitignore` before committing to a public repository.
- Run Playwright accessibility & screenshot sweeps against a freshly seeded local stack covering the three new screens (`Executive`, `Decision History`, `Intelligence`).
- Complete external production release gates (GitHub Actions billing, customer OIDC IdP + MFA, off-site backups with measured RPO/RTO, `/metrics` auth & alerting, independent security review, paying pilot baseline).
