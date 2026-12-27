# MineAssure Independent Verification and Release Readiness, 27 December 2026

Scope. Independent verification of the upgraded MineAssure tree under Master Prompt 2. No production deployment or history rewrite was performed. All figures in this document are verified from commands executed on 27 December 2026 unless marked otherwise.

All South Australian drilling benchmark figures are controlled synthetic test scenarios, not genuine contractor invoices, actual losses, recovered savings or paying customer deployments.

## 1. Release classifications

| Item | Classification | Why |
| --- | --- | --- |
| Commercial document protection in `.gitignore` | IMPLEMENTED AND INDEPENDENTLY VERIFIED | `git check-ignore` confirms the four sensitive paths are ignored; `git ls-files` confirms they are not tracked in the current index. |
| Public API parity | FAILED (deployment gap) | Public `https://mineassure-api.vercel.app/openapi.json` exposes 99 paths. Local `docs/openapi.json` and the restarted local API expose 122 paths. 23 enterprise routes are not deployed. |
| Original SA drilling fixture equivalence | EXTERNALLY BLOCKED | `MineAssure-Drilling-Benchmark.zip`, `MineAssure-Evidence.zip` and `MineAssure-E2E-Evidence.zip` were not found in the workspace, Downloads, Desktop or Documents. Equivalence to the original supplied files cannot be claimed. |
| Synthetic SA drilling benchmark math and workflow | IMPLEMENTED AND INDEPENDENTLY VERIFIED | `apps/api/app/benchmarks/sa_drilling.py` constructs 16 records, 2,434 m, USD 150.00/m, Round 1 373,600 / 341,250 / 23,850 / 8,500, Round 2 373,600 / 365,100 / 0 / 8,500. Values are inputs to a fixture, not expected-total branches in application logic. |
| P0-001 transaction reliability, idempotency, outbox | IMPLEMENTED BUT CONDITIONS APPLY | `expire_on_commit=False`, response preparation before commit, idempotency ledger and transactional outbox are present. Real committed-session reproduction is executed separately from savepoint fixtures. Serverless Neon behaviour remains unverified. |
| P0-002 evidence classification and non-double-counting | IMPLEMENTED AND INDEPENDENTLY VERIFIED | Six evidence states and `R002.quantified_amount = None` for `quantity_unknown`, `disputed` and `expired_or_invalidated` are present and tested. |
| P1-003 work-type descriptions | IMPLEMENTED AND INDEPENDENTLY VERIFIED | Ten work classifications resolve through `resolve_line_description`, explicit descriptions are preserved. Contractual calculation support per activity requires customer-specific validation. |
| Decision History and What Changed | IMPLEMENTED AND INDEPENDENTLY VERIFIED | 1 changed line, 15 unchanged, +USD 23,850 supported, −USD 23,850 unverified, variance unchanged. Original assessment remains retrievable. |
| Held-out financial generalisation | IMPLEMENTED AND INDEPENDENTLY VERIFIED (engine level) | 148 independent financial scenarios passed, 2 credit and reversal cases explicitly unsupported. See `docs/research/held-out-financial-validation.json`. |
| Backend lint, format, engine typing | IMPLEMENTED AND INDEPENDENTLY VERIFIED | Documented checks `ruff check app tests`, `ruff format --check app tests`, `mypy app/engine.py --ignore-missing-imports` pass. `make lint` (`ruff check .`) fails on 28 pre-existing scaffold issues in `apps/api/alembic` generated files. |
| Rust assurance conformance | IMPLEMENTED AND INDEPENDENTLY VERIFIED | 9/9 passed. |
| Python assurance package | IMPLEMENTED AND INDEPENDENTLY VERIFIED | 37/37 passed. |
| Proof bundle verifier | IMPLEMENTED AND INDEPENDENTLY VERIFIED | 11/11 vectors and claim/schema self-check passed. |
| Frontend lint and build | IMPLEMENTED AND INDEPENDENTLY VERIFIED | `npm run lint` and `npm run build` pass. |
| Browser-level E2E and accessibility | IMPLEMENTED AND INDEPENDENTLY VERIFIED | After fixing mobile `.metric-share` contrast and explicit pilot-site selection in the screenshot test, `npm run test:e2e` passed 9/9 in 1.3m, covering desktop accessibility across all 17 navigation screens, mobile accessibility, finance journeys and screenshots. |
| Native PDF for IC reports | PARTIALLY IMPLEMENTED | JSON and printable HTML exports only. |
| Outbound webhook delivery worker | PARTIALLY IMPLEMENTED | Webhook configuration, sandbox payloads and transactional outbox exist, no delivery dispatcher. |
| Web UI OIDC sign-in and callback | PARTIALLY IMPLEMENTED | Backend authorization code + PKCE ready, UI still uses `dev-login`. |
| Production-safe metrics access | IMPLEMENTED AND INDEPENDENTLY VERIFIED | `METRICS_TOKEN` required in production and `X-Metrics-Token` checked on `/metrics`; `test_metrics_requires_operator_token_when_configured` passes. Vercel environment variable not yet set. |
| Backup and recovery procedures | PARTIALLY IMPLEMENTED | `scripts/backup-local.py` restore rehearsal documented; no off-site backup service or agreed RPO/RTO. |
| Staging deployment | EXTERNALLY BLOCKED | No authorised staging deployment or Vercel token was used in this exercise. |
| Independent security assessment | EXTERNALLY BLOCKED | Requires an independent reviewer and an authorised target. |
| Customer validation and willingness to pay | EXTERNALLY BLOCKED | No customer pilot or commercial commitment exists. |

## 2. Latent risks found by independent review

- Disputed and expired evidence flags previously appeared only in `LineReconciliation.explanation` while `eligible` ignored them, so a direct engine caller passing those flags with evidence references and positive verified quantity still received a positive supported amount. Fixed in `app/engine.py` by excluding both states from eligibility and suppressing `R002.quantified_amount`; covered by the extended `test_p0_002_explicit_zero_partial_expired_disputed_states` test.
- The held-out calculator is independent of `app.engine` in its formulas and fixtures, but it was written during this verification session. It is generalisation evidence on unfamiliar records, not an external blind benchmark.
- `make lint` does not match `scripts/verify-local.ps1`. The former runs `ruff check .` and fails on generated Alembic scaffolds, while the latter checks `app tests` and passes.
- `/metrics` previously had no authentication in production. The fix requires `METRICS_TOKEN` to be provisioned before any production deployment with `ENVIRONMENT=production`.
- `alembic check` initially failed on two index discrepancies. `Notification.read_at` was indexed by migration 0017 but not declared in `app/models.py`, now fixed with `index=True`. The project-local database also lacked `ix_impact_review_tasks_superseded_instrument_id` because migration 0018 had been corrected after that database was first migrated; the index was created locally and `alembic check` now reports no new upgrade operations.

## 3. Deployment and rollback instructions

Staging preparation, no production deployment authorised.

1. Snapshot the current tree and ensure the four ignored commercial path families remain out of any commit. `git status --short --untracked-files=all` must not list `MineAssure_LYNAI_*.pdf`, `MineAssure_Product_Requirements_Document_*.pdf`, `docs/pitch/xuance-*` or `docs/research/xuance-*.md`.
2. Create an isolated staging database on the target host. Run `alembic upgrade head` from `apps/api` with the staging `DATABASE_URL`. Verify `alembic check` reports no drift.
3. Set `ENVIRONMENT=production` only after configuring distinct 32 byte or longer `SECRET_KEY`, `SIGNING_KEY_SECRET`, `METRICS_TOKEN`, a non-default staging database role, `ALLOW_DEMO_LOGIN` policy, and `CORS_ORIGINS` for the staging web origin. `METRICS_TOKEN` must differ from both signing secrets.
4. Deploy the API build and web build from the same commit. Confirm `/openapi.json` has 122 paths, `/health` and `/ready` pass, and `/metrics` returns 403 without `X-Metrics-Token` and 200 with it.
5. Repeat the committed-transaction P0 reproduction and the browser smoke test against staging with synthetic accounts only.
6. Rollback: redeploy the previously verified API and web artifacts and point `DATABASE_URL` to the pre-upgrade database snapshot. Migration 0019 is additive, so application rollback does not require downgrading schema unless a new column causes an incompatibility. Do not downgrade an actively written database without a tested backup.

## 4. Executive release-readiness verdict

The local implementation is substantially stronger than the version on the public API, and the core financial semantics survive 148 held-out engine scenarios plus the 16-line synthetic drilling benchmark. It is not release ready until the 23 enterprise routes are deployed to a verified staging environment, the full backend suite passes in one uninterrupted run on the final tree, browser E2E passes on the final tree, and the staged P0 reproduction passes against the deployed database topology. Xuan-Ce should be approached with a reproducible demonstration of Decision History and What Changed only after those gates are closed.
