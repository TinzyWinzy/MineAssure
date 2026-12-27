# MineAssure implementation status

Updated: 8 December 2026. Release: **verified synthetic local pilot; not a production release**.

## DONE â€” implemented local pilot

- React/TypeScript interface: sign-in, scoped site selection, dashboard/drill-down, contractors, contracts, immutable version history and revision drafting, evidence registration/import/independent attestation, invoice input/import/review, investigations/comments, finance approvals, immutable exports, audit and site/user administration.
- Server-derived identity with fresh tenant/site/role grants, independent contract/evidence/finance decisions, USD 50,000 per-line finance authority, stale-version rejection, live membership revocation and fail-closed hosted configuration.
- Effective approved USD hourly terms, Decimal arithmetic and separate supported, unverified, quantified variance and approved categories. Golden A: $40,000 = $34,800 supported + $5,200 variance. Missing evidence remains unverified and cannot be approved.
- PostgreSQL allocation locking, frozen reconciliation snapshots/hashes, supersession/release, immutable decisions, partial approval, export idempotency and artifact hash verification. Malformed or legacy provenance is quarantined.
- Durable reconciliation worker: scoped jobs, immutable invoice input identity, execution-time authorization, SKIP LOCKED claims, lease tokens/expiry, three-attempt retry bound, atomic reconciliation/completion, crash recovery and dead-letter status. UI polls job progress.
- Draft CRUD for suppliers, contract terms, unattested evidence and unassessed invoices, including line add/edit/remove and contract associations. Revision conflicts, finalized history and referenced deletions are protected and audited.
- Files workspace: staged CSV/XLSX upload, column mapping, preview, row/field validation, atomic commit, created-record associations and original/processed/error downloads. Original bytes/checksum and input lineage are retained. A tenant administrator can purge original bytes after import while checksum, processed rows, errors, record links and audit history remain. Separate independent verifier account included.
- Mathematical outcomes: explicit formula steps, amount conservation, frozen invoice/contract/evidence sources, verifier and review provenance, linked-record navigation and CSV/JSON outcome reports.
- Native Windows PostgreSQL/API/worker/web startup, stop and verification scripts. Docker is bypassed per user direction; retained Compose configuration is optional and unverified in this revision.
- Native snapshot-consistent backup/restore rehearsal, measured persisted reconciliation benchmark, refreshed OpenAPI, example inputs, financial semantics, threat model, UAT and deployment documentation.
- CI configuration includes backend checks, frontend build and Playwright finance/admin/mobile accessibility/file-processing/CRUD journeys. Hosted CI has not been executed in this workspace.

## Verified commands and actual results

| Check | Result |
| --- | --- |
| `pwsh -File scripts/start-local.ps1` | Native PostgreSQL 16.15, migrations through 0006, seed, API, worker and web started; readiness confirmed. |
| `pwsh -File scripts/stop-local.ps1`, then start again | Passed: recorded process trees stopped, database retained and services restarted. Repeated startup reused running processes. |
| `pwsh -File scripts/verify-local.ps1` | Passed: backend Ruff lint/format, Alembic upgrade/drift, engine mypy, 126 PostgreSQL tests, frontend lint/build. |
| `pytest` portion of verification | **126 passed**, one upstream Starlette/httpx deprecation warning. Includes golden financial cases, RBAC/IDOR/SoD, concurrent allocation, concurrent worker claims, retry/replay, revocation and immutable export tests. |
| `npm run test:e2e` | **5 passed**: file upload/mapping/ingestion â†’ invoice edit â†’ evidence links â†’ mathematical output; supplier/invoice CRUD; independent evidence â†’ queued assessment â†’ partial finance approval/export; mobile WCAG A/AA axe smoke checks and no page overflow; site/user provisioning and revocation. |
| `python scripts/benchmark-persistence.py` | 1,000 persisted lines in **11.8475 s**. Includes rate/evidence queries, locks, allocations, snapshots, findings/cases and output. Excludes fixture ingestion and network HTTP. Benchmark data rolled back. |
| `python scripts/backup-local.py` | Passed: snapshot-consistent dump restored into a separate native database; all **26 table counts matched**. Source database unchanged. |
| `python scripts/export-openapi.py` | Refreshed `docs/openapi.json` with implemented routes. |
| `npm install` audit | 0 frontend vulnerabilities reported at installation. No full backend vulnerability audit is claimed. |

Backup identifiers and exact reference environment are in `verification-delivery.md`. Start, verify and stop instructions are in `local-development.md`.

## PARTIAL â€” remaining master-build requirements

- Production OIDC/SSO/MFA and customer-specific approval/delegation configuration are not implemented. Development auth is disabled outside development/test.
- Application tenant/site checks are tested; PostgreSQL RLS is implemented on all
  org-scoped tables (migration 0011, role ``mineassure_app``, tenant GUCs set per
  request, production startup guard) and verified by a dedicated security suite.
  Composite database isolation constraints remain outstanding.
- The staged file workflow supports CSV/XLSX up to 2 MiB / 500 rows, with column mapping. XLSX uses the first worksheet and reviewed values only. Durable large-file ingestion remains outstanding; the worker handles reconciliation. The older one-step CSV endpoint retains its 256 KiB limit.
- Binary document quarantine, malware scanning, private storage/signed retrieval and complete review bundles remain outstanding.
- Cases support findings and comments. Full assignment/dispute/override/appeal/reversal policy, customer fuzzy duplicate detection and partner dataset sharing are not implemented. Decided invoices require a separately implemented reversal workflow before rerun; partners are denied general datasets.
- Contract revisions support effective-dated USD hourly rates and per-line caps. Other currencies, tax, aggregate-period caps, minimum/standby and approved variation pricing require additional policy and tests.
- Type checking passes for the pure engine and frontend. Whole-backend mypy still reports legacy SQLAlchemy Column typing and optional-value errors; no claim of full backend typing is made.
- API pagination exists for key resources; some lists remain bounded. Broad automated UI coverage, load/soak testing and a full accessibility audit beyond the tested journeys remain outstanding.

## NOT STARTED â€” external/customer release gates

Production hosting approval, identity-provider provisioning, customer data-use permission, jurisdiction/tax/pricing policy sign-off, independently trusted operational sources, retention/SLA/monitoring, encrypted off-site scheduled backups and measured production RPO/RTO. No ERP, payment, Anaplan or telemetry integration is connected. Customer UAT and independent production security review are not complete.

## CRUD and file-processing correction (26 October 2026)
The previous delivery lacked record edit/delete controls, staged file ingestion and visible calculation/source drill-through. These have now been implemented. See operating-workflows.md for the exact controls and workflow. The new backend tests cover allowed/stale/protected CRUD, edited-input separation of duties, XLSX/CSV mapping/atomic ingestion, output hashes, source associations, mathematical conservation and undetermined missing-evidence outcomes. Final browser results are recorded in verification-delivery.md.

## Data hygiene and key custody (28 October 2026)

- Added `docs/data-classification.md` with field-level levels (C1ï¿½?"C5), emitted-data inventory, retention notes and pre-customer open items.
- Migration `0010` adds `import_batches.purged_at/purged_by` and removes `evidence_files.scan_status`. The flag implied malware scanning that no code performed; the table has no writer. Quarantine must return with a real scanner and writer.
- `POST /api/v1/ingestion/{batch_id}/purge` (tenant administrator) removes original bytes after import, keeps checksum/processed rows/errors/record links, writes a `file.source_purged` audit event, is idempotent, and makes the source download return 410. Staged/validated batches are refused. UI control added to the Files results panel.
- Signing-key encryption is now separated from the session secret: `SIGNING_KEY_SECRET` is required in production and must differ from `SECRET_KEY`. Existing development keys remain readable through a dev/test-only fallback; production has none. This remains server-side custody, not user-held non-repudiation.

| Check (28 October 2026) | Result |
| --- | --- |
| `pytest -q` | **138 passed**, one upstream Starlette/httpx deprecation warning. Includes purge authorization/lineage/410 tests and signing-secret configuration tests. |
| `ruff check app tests`, `ruff format --check app tests` | Passed; 42 files already formatted. |
| `alembic check` against migrated `mineassure_test` | **No new upgrade operations detected.** |
| `mypy app/engine.py` | Success: no issues found in 1 source file. |
| `npm run format`, `npm run lint`, `npm run build` | Passed; TypeScript/Vite build produced 28 modules with no lint findings. |
| Playwright journeys | **Not rerun** for this change. A development stack was already listening on 5173/8000 running pre-change code; restarting it was left to the operator. |

## Row-level tenant isolation (13 November 2026)

- Migration `0011` creates the ``mineassure_app`` database role (no password;
  operations sets it before production), enables row-level security without
  FORCE on every org-scoped table, and installs tenant isolation policies via
  the ``app_tenant_visible`` helper. The helper fails closed when no tenant
  context is set, narrows to the request organisation when
  ``app.current_org_id`` is set (after ``scope()``), and falls back to the
  caller's memberships otherwise so detail routes that fetch-by-id before
  scoping remain correct. Child tables without ``org_id`` are protected through
  their visible parent.
- ``app/db.py`` sets/clears the tenant GUCs per request; ``get_db`` clears them
  in finally so a pooled connection never leaks tenant context.
- ``app/auth.py`` sets ``app.current_user_id`` after authentication.
- ``app/main.py`` fails startup in production if the connection is a superuser,
  has BYPASSRLS, owns ``invoices``, or RLS is not enabled.
- The worker continues on an owner URL because it claims jobs across tenants;
  this is documented in the runbook as a residual configuration requirement.

| Check (13 November 2026) | Result |
| --- | --- |
| `pytest -q` (includes 8 new RLS tests in `tests/test_rls.py`) | **146 passed**, one upstream Starlette/httpx deprecation warning. |
| `ruff check app tests`, `ruff format --check app tests` | Passed. |
| `alembic check` against migrated `mineassure_test` | **No new upgrade operations detected.** |
| `mypy app/engine.py` | Success: no issues found in 1 source file. |

## Fresh verification (7 December 2026)

| Check | Result |
| --- | --- |
| `pytest -q` against the project-local PostgreSQL 16 instance, `mineassure_test` | **146 passed**, one upstream Starlette/httpx deprecation warning, 107.40 s. |
| Assurance conformance suite | **28 passed**, Ruff clean. |

The API suite was rerun after the row-level security commit, so the 146-test claim is reproduced on the current tree and not only recorded from 13 November. The assurance suite is separate and needs no database.

## Reversal workflow (8 December 2026)

- Added the append only `reversals` table with tenant RLS (migration `0012`), request and decision endpoints, independence checks against the original approver, the preparer and the attester, dual control between requester and decider, and a compensating export that leaves the original batch untouched.
- `pytest -q` **153 passed**, one upstream warning, 120.85 s. Seven reversal workflow tests were added.
- `alembic check` **No new upgrade operations detected.**
- Ruff check and format passed.
- The reversal UI panel and contractor facing dispute view remain outstanding. See `docs/ADRs/002-reversal-and-dispute.md`.

## Unit-general assurance (8 December 2026)

- Supported units are hour, tonne and metre across contract rate lines, evidence, invoice lines and staged ingestion. Contract creation persists the requested rate unit. Unsupported units are rejected with 422.
- The engine prices any unit at a matching unit rate and treats a contract and invoice unit mismatch as unverified.
- `pytest -q` **159 passed**, 31.84 s. Web `tsc`, Vite build, oxlint and Prettier passed.
- Weighbridge and tonne evidence policy and drilled-metre policy remain outstanding. The record editor now exposes and preserves units.

## Contractor disputes (8 December 2026)

- Added the disputes register with tenant RLS (migration `0013`), a create endpoint, scoped list and detail, and a guarded state machine. AP can move a dispute to review, finance alone can resolve, escalate or withdraw. Resolution requires a reason and never changes an approved amount by itself.
- 9 dispute tests. Full API suite **168 passed**, 34.33 s. `alembic check` reports no drift. Ruff check and format clean.
- Web screen for recording a dispute against an invoice line and transitioning its state. `tsc`, Vite build and oxlint pass.
- The contractor facing portal and the dispute evidence bundle remain outstanding.

## Dispute evidence bundle (8 December 2026)

- Added `GET /disputes/{id}/bundle`, a deterministic JSON pack with a SHA-256 content hash in the body and the `X-Bundle-SHA256` header. It carries the dispute, invoice line, evidence allocations, attested work records, runs, line results, findings, approvals, reversals and audit events.
- Full API suite **170 passed**, 37.79 s. Web build, lint and format pass.
- The Disputes screen offers the bundle as a download.
- The contractor facing portal remains outstanding.

## Rust assurance core spike (8 December 2026)

- ADR-003 records the boundary. tRPC is not adopted because the API is Python, and the OpenAPI contract is the source for a typed client instead. Rust is adopted only as a second implementation of the assurance core for SDK distribution, not in the request path.
- Added `packages/assurance-rs`, a dependency free crate with exact integer money, quantity and rate primitives, half open date intervals and evidence conservation.
- `cargo test` **9 passed**. A CI job was added, hosted execution has not been observed.

## Finding validation ladder (8 December 2026)

- Borrowed from the Sentinel Zero validation engine and invariant reporting, recorded in ADR-004. The assurance core adds `ValidationStatus`, `FindingValidation`, remediation on findings, invariant I15 for the validation ladder and differential proof, and invariant I16 for remediation on high severity findings.
- The scalar confidence score was rejected as false precision. Evidence states remain explicit.
- Assurance conformance suite **35 passed**. Package version `0.3.0`.

## Demonstration host readiness (8 December 2026)

- Fixed a real navigation defect that the browser suite had been failing on since the screen split. The fixed sidebar had no scroll container, so at 1280x720 the Settings link rendered at y=763 and could be reached neither by the page nor by Playwright. The administrator provisioning journey timed out for that reason. `index.css` now scrolls inside the sidebar.
- Added `ALLOW_DEMO_LOGIN`. A hosted demonstration still runs production guards, and production mode hard disables development login, so without a bounded switch the demo has no entry point. Outside development and test the flag permits password login only for `@demo.local` accounts and logs a warning at startup.
- Added `scripts/reset-demo.py`. It refuses in production, refuses as `mineassure_app`, refuses when any organisation other than `org-demo` exists, preserves `alembic_version` and reseeds the fixture. A demonstration is stateful because approvals are immutable, so a reset between visitors is a requirement, not a convenience.
- Added `docs/deployment-vercel.md`, reduced `apps/api/vercel.json` to a region pin, and declared `app.main:app` as the Vercel entrypoint in `pyproject.toml`, because a rewrite to a Python file path is the older pattern and returns 404 under the FastAPI framework preset. The hosted deployment has **not been executed** because it needs Vercel, Neon and R2 credentials.
- The inline serverless drain now logs failures at warning level with a traceback. It previously logged at debug, so a stuck job and a slow job looked identical.

| Check (8 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against native PostgreSQL | **171 passed**, 58.28 s, one upstream Starlette/httpx warning. |
| `npm run test:e2e` | **5 passed**, 25.9 s, including the admin journey that failed before the sidebar fix. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 47 files formatted. |
| `npm run lint`, `format:check`, `build` | Pass, 40 modules. |
| `scripts/reset-demo.py --yes` | Emptied 29 tables, preserved `alembic_version`, reseeded the demo. |

- GitHub Actions has not executed since 28 October 2026. Every run created on 8 December failed in about three seconds without running a step, with the annotation that the account is locked due to a billing issue. Hosted CI is therefore not evidence for any December change, and the GHCR publish job is dormant until billing is restored.

## Suspected duplicate candidates and GitHub pattern research (11 December 2026)

- Researched the most popular GitHub skill collections and the product repositories whose mechanisms map to MineAssure. Star counts were read from the GitHub API on 2026-12-11. The ranked adoption and rejection record is `docs/research/github-patterns-10x-blueprint.md` and `docs/ADRs/005-github-patterns-and-suspected-duplicates.md`.
- Added a suspected duplicate candidate under PRD rule R003. The engine matches an exact contractor fingerprint across work code, unit, quantity, unit price and service date under a different invoice, and it matches a normalised supplier reference for the same contractor and work code. The finding is high severity, states the prior invoice and basis, carries no quantified amount and changes no supported, unverified or variance amount. Persisted runs record the candidate in the line snapshot and use rule set `pilot-1.2`. Matching stays scoped to one organisation, site and contractor.
- Added assurance invariant I17 so a suspected duplicate candidate with a quantified amount or without remediation fails conformance. Assurance package version is now 0.4.0 and the generated ontology was regenerated from code. Customer tolerance policy and measured false positive rates remain open under FR-04, so no duplicate saving is claimed.
- Exporting the OpenAPI schema during this change showed the checked in `docs/openapi.json` predates the dispute and unit endpoints. The stale document was not refreshed in this slice. Refreshing it is the first step of the generated TypeScript client follow up in ADR-005.

| Check (11 December 2026, reproduced this session) | Result |
| --- | --- |
| `pwsh -File scripts/verify-local.ps1` | Exit 0. Ruff check and format clean, Alembic reported no new upgrade operations, mypy on the engine reported no issues, API pytest **182 passed** in 84.09 s with one upstream Starlette/httpx warning, web lint and build passed with 40 modules. |
| API engine tests within the full suite | 49 tests in `test_engine.py`, including the new suspected duplicate cases. |
| Assurance conformance suite | **37 passed**. Ruff check and format clean for the package. |
| New persisted suspected duplicate tests | 2 passed against native PostgreSQL, covering candidate persistence with unchanged amounts and no cross site matching. |

## Vercel hosting fixes for Neon integration and Blob storage (11 December 2026)

- Aligned both dependency manifests by adding boto3 to the pyproject dependency list, because requirements.txt already carried it for the optional S3 backend and a host that reads only one manifest would otherwise miss it.
- Added a private Vercel Blob storage adapter behind the existing storage interface, using the Blob REST endpoints and private access headers from the official SDK source. Unit tests with a fake transport cover put, get, exists, delete and missing token behaviour without contacting a real store.
- Fixed the cron drain for Vercel Cron. The endpoint now accepts the Authorization Bearer secret form that Vercel sends, keeps the manual header form, fails closed in production when no secret is configured, and exposes a GET cron path outside the authenticated job polling namespace. A daily cron entry was added to the API vercel.json.
- Updated the Vercel deployment document to use the Neon Marketplace native integration with the direct unpooled string rebuilt through the mineassure_app role, and a connected private Blob store with STORAGE_BACKEND=vercel. The hosted deployment has still not been executed from this workspace, so hosted behaviour remains unverified until provisioning completes.

| Check (11 December 2026, reproduced this session) | Result |
| --- | --- |
| `pwsh -File scripts/verify-local.ps1` | Exit 0. **189 passed** in 120.62 s with one upstream warning. Ruff clean, Alembic no drift, engine typing clean, web lint and build passed. |
| Assurance conformance suite | **37 passed**. |
| New Blob adapter tests | 5 passed against a fake transport. |
| New cron drain tests | 2 passed against native PostgreSQL, covering Bearer and manual header acceptance, wrong secret rejection and production fail closed behaviour. |

## Hosted synthetic demonstration on Vercel (11 December 2026)

- Created Vercel projects mineassure-api and mineassure-web in the nexus-agronomics team by CLI link. Installed the Neon native integration on the API project, which provisioned a Neon database and injected pooled and unpooled connection variables. Created the mineassure_app role by SQL, ran migrations and the synthetic seed as the database owner over the direct connection, and set production variables including APP_DATABASE_URL for the direct application role connection, distinct session and signing secrets, a cron secret, worker lazy drain, demo login bounds and STORAGE_BACKEND=vercel.
- Created a private Blob store in fra1 and connected it to the API project. The adapter round trip against the real store passed for put, exists, get and delete after the SDK header set was aligned from the official SDK source. Staged imports still persist bytes in Neon at the current pilot limit, so Blob wiring behind the storage interface remains a follow up and no upload claim through Blob is made.
- Deployed both projects to production by CLI. Application SSO deployment protection was disabled on both synthetic demo projects so the demo links open without a Vercel team login, while application authentication and the demo.local login bound remain in force. The GitHub login connection has not been added on the Vercel account, so pushes do not auto deploy until that dashboard step is completed.
- Hosted verification reproduced in this session gave health ok and readiness ready on the production API domain, a successful demo login, dashboard totals of invoiced 47200 and supported 34800 and unverified 7200 and variance 5200, a 401 for the cron path without a secret, and a browser sign in on the production web domain showing the same totals with no page errors. Preview deployments are not configured with the per branch application role yet and will fail loudly at the startup guard until that wiring exists. Production release gates for real client data are unchanged.

## RFC standards alignment (13 December 2026)

- Researched the RFC Editor subject index and recorded the full fit map at `docs/research/rfc-subject-fit-map.md`, with the decision at `docs/ADRs/006-rfc-standards-alignment.md`. Six standards were adopted where a trust boundary or an external verifier exists, and identity standards were deferred because no customer identity provider exists to test against.
- `app/jcs.py` implements RFC 8785 canonicalization over I-JSON and rejects NaN, Infinity, lone surrogates, non-string keys and integers that do not round-trip through a double. `app/attestation.py` hashes with JCS and keeps the legacy encoder plus a classifier so earlier attestations stay verifiable.
- `app/merkle.py` implements RFC 9162 tree hashing, inclusion proofs and consistency proofs with their verification algorithms. `app/routers/audit_log.py` exposes the audit checkpoint, inclusion proof and consistency proof, and a POST checkpoint signs the statement as an ES256 JWS and appends it to the audit log.
- `app/jws.py` adds compact ES256 JWS, EC JWK export and RFC 7638 thumbprints. `GET /signing/keys/{user_id}/jwks` publishes a user's active P-256 keys.
- `app/problem_details.py` makes every error path RFC 9457 `problem+json` while keeping the legacy `detail` and `error` members. Download responses now carry RFC 9530 `Content-Digest` and `Repr-Digest`. New primary keys are RFC 9562 UUIDv7 through `app/ids.py`.
- `docs/openapi.json` was regenerated. This also clears the 11 December note that the checked-in schema predated the dispute and unit endpoints.

| Check (13 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **342 passed**, 43.10 s, one upstream Starlette/httpx deprecation warning. |
| New standards tests | 151, covering RFC 8785 Table 1 vectors, UTF-16 key order, exhaustive Merkle inclusion proofs for tree sizes 1 to 64, consistency pairs up to 33, JWS round trip and tamper rejection, JWK thumbprints, UUIDv7 layout and monotonicity, checkpoint API proofs and JWS verification through JWKS, and problem-details envelopes. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 63 files formatted. |

Not established. No external timestamp authority, no production identity provider, no independent security review, and no customer has retained a signed checkpoint root. The dispute bundle still uses its 1.0 legacy canonical hash because recipients may already verify it. A versioned JCS migration is recorded as a follow up in ADR-006.

## POC discrepancy detection baseline (13 December 2026)

- Added a seeded, labeled synthetic corpus (`apps/api/app/poc_corpus.py`), a scoring harness (`apps/api/app/poc_eval.py`) and a runner (`scripts/score-corpus.py`). The record is `docs/poc-detection-baseline.md` and the machine report is `docs/research/poc-corpus-report.json`.
- The corpus has **88 scenarios** from 29 templates over 3 seeded variants, covering all seven rule codes, clean and legitimate cases that must not fire, single discrepancies and compound failures. Labels are declared by construction, not read back from the engine.
- `scripts/score-corpus.py` reports **PASS**, with precision 1.0 and recall 1.0 for R001, R002, R003, R004, R006, R007 and R008, 9 of 9 suspected duplicate candidates with no false candidate, 88 of 88 amount outcomes correct, and zero amount conservation violations.
- The corpus exposed that `find_rate_line` bound a line with no work code to the first contract rate line. It now requires an explicit work code, so such a line stays unverified under R006. This is a safer behaviour, not a claim that a real invoice hit it. Two engine tests were added.

| Check (13 December 2026, reproduced this session) | Result |
| --- | --- |
| `python scripts/score-corpus.py` | **PASS**, 88 scenarios, all rules precision and recall 1.0, exit 0. |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **353 passed**, 65.74 s, one upstream Starlette/httpx deprecation warning. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 67 files formatted. |

Not established. The corpus is engine-level and synthetic. It does not measure document extraction from a real PDF invoice, the persisted path for all 88 scenarios, performance at volume, or behaviour on customer data. The customer shadow-mode measurement remains the gate.

## Document intake, quarantine, OCR and mapping (13 December 2026)

- Added a fail-closed document quarantine (`apps/api/app/quarantine.py`) and extraction (`apps/api/app/extraction.py`), wired into the existing staged ingestion path. The record is `docs/document-intake.md`.
- Quarantine has no bundled scanner. With none configured the verdict is `unscanned` and the document is refused. `ALLOW_UNSCANNED_DOCUMENTS` permits it for synthetic demos only and production configuration rejects the flag. A ClamAV adapter maps exit 0 to clean, 1 to infected with the parsed signature and anything else to error.
- Text PDFs are extracted with PyPDF2 using positioned text runs, and images with the installed Tesseract 5.5 TSV output. Positioned words become a table, and the existing human mapping, typed validation and atomic commit stages remain the gate. Mapping suggestions are shown but never bypass the mapping step.
- Scanned PDFs are refused with a precise reason because no page rasterizer is a dependency. `InfoPacket.pdf` is used as the real fixture for that refusal.
- PyPDF2 3.0.1 is now a declared dependency. It was installed but undeclared. It emits a deprecation warning in favour of pypdf, which is recorded as follow-up debt.

| Check (13 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **375 passed**, 145.07 s, one upstream Starlette/httpx warning and one PyPDF2 deprecation warning. |
| New document tests | 22, including real PDF extraction, real OCR on a committed screenshot, scanned PDF refusal, infected and unscanned refusal, and the API stage path. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 72 files formatted. |

Not established. OCR accuracy on real invoices, OCR of scanned PDFs, malware scanning with a real engine, image pixel limits, and Tesseract hardening against hostile images all remain open. The machine has Tesseract but no ClamAV, so the scanner adapter is tested with a fake runner only.

## Document intake gaps closed (13 December 2026)

- Migrated PDF reading from the deprecated PyPDF2 to pypdf 7.3.1. The deprecation warning is gone and the dependency is current.
- Added scanned PDF OCR through the pdfium renderer (pypdfium2 5.15.2) at a bounded DPI. A page of the committed scanned `InfoPacket.pdf` is rendered and OCRed in the suite, so the previously refused case is now a working, tested path.
- Added header-only image dimension parsing for PNG, JPEG and TIFF with limits of 10000 pixels per side and 40 million pixels total, so an oversized or bomb-style image is refused before any decoder or OCR engine sees it.
- Added an OCR accuracy harness (`apps/api/app/ocr_eval.py`) using word error rate. The clean rendered table fixture scores **0.0**. That is a floor for the harness, not an estimate for a scanned invoice.
- Pillow 13.0.0, pypdf 7.3.1 and pypdfium2 5.15.2 are declared dependencies.
- A real defect was found by the new tests. Tesseract output was decoded with the Windows locale codec and could crash on non-ASCII bytes. Subprocess output is now decoded as UTF-8 with replacement in both OCR and ClamAV adapters.

| Check (13 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **381 passed**, 40.46 s, one upstream Starlette/httpx warning. |
| Document tests | 28, including scanned PDF render and OCR, real OCR on a screenshot, image dimension limits, oversize refusal and the OCR word error baseline. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 74 files formatted. |

Still open. Malware scanning with a real engine is blocked because ClamAV is not installed on this host. OCR accuracy on real invoices needs a labeled customer sample. Full sandboxing of Tesseract and pdfium is an operating-system control.

## Open blockers worked (13 December 2026)

- **Password hashing, RFC 9106.** New passwords use Argon2id through argon2-cffi 25.1.0. Existing bcrypt hashes still verify, and a successful login rehashes them, so no user is locked out and no stored hash is invalidated. Work factors are settings so tests can lower them, with production defaults of 3 passes, 64 MiB and 4 lanes.
- **Real malware engine.** The earlier statement that no engine was available was wrong for this host. Windows Defender ships a command line at `MpCmdRun.exe`, and a `WindowsDefenderScanner` adapter now uses it, selected with `MALWARE_SCANNER=defender`. It is tested for real against a clean file and the EICAR test file, which it reports as a named threat. The ClamAV adapter remains for portable deployments and is still fake-runner tested only.
- **Dispute bundle hash, version 1.1.** The bundle now declares `bundle_version` 1.1 and `content_hash_alg` sha256-jcs, and hashes with RFC 8785 instead of the legacy encoder. A recipient can reproduce the hash with any JCS library. Version 1.0 recipients are unaffected because the version field identifies the encoding.

| Check (13 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **390 passed**, 17.06 s, one upstream Starlette/httpx warning. |
| New tests | 9, covering Argon2id hashes, bcrypt compatibility, rehash on login, no rehash on failure, Defender exit code mapping, a real Defender scan, and JCS bundle reproducibility. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 74 files formatted. |

Remaining blockers and their owners. Production identity needs a customer identity provider. OCR accuracy on real invoices needs a labeled customer sample. ClamAV is not installed here, though Defender covers this host. Sandboxing of Tesseract and pdfium is an operating-system control. RFC 3161 timestamping needs a timestamp authority. The persisted corpus across all POC scenarios is engineering work that remains.

## Persisted POC corpus (14 December 2026)

- Added `apps/api/tests/test_persisted_corpus.py`, which runs the discrepancy classes through the database-backed API rather than the pure engine. Seven parametrized cases assert the exact finding set, exact amounts and the approval outcome, and one uploaded three-row invoice CSV is carried through stage, mapping, validation, commit and reconciliation with per-row findings.
- The persisted path corrected two engine-only labels. Missing evidence also raises R002 because verified quantity is zero, and an out-of-window line with no effective contract version also raises R006. Both are correct and are recorded in `docs/poc-detection-baseline.md`.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **398 passed**, 13.23 s, one upstream Starlette/httpx warning. |
| New persisted corpus tests | 8, all passing. |

Still open. The generated TypeScript client from OpenAPI is the next approved slice. Real customer invoice data remains blocked on pilot authorization.

## Generated TypeScript client (14 December 2026)

- Generated `apps/web/src/generated/api.d.ts` from `docs/openapi.json` with openapi-typescript 7.13.0, covering 81 operations, 76 of which carry a JSON response schema.
- `apps/web/src/api.ts` now exports `ApiResponse`, `ApiBody` and `apiOp`, a typed wrapper over the same fetch and error handling as `api`. `ApprovalForm` uses it for the finance approval call, so a backend contract change fails `tsc` instead of a runtime request. Parameterised paths still use the untyped `api` until a path builder exists.
- Added `npm run generate:api` and `npm run check:api`, the latter regenerates and fails on a git diff, so schema drift is caught in CI.
- openapi-typescript declares a TypeScript ^5 peer range while the app builds on TypeScript 6.0.3. The generated types compile cleanly under 6, and `apps/web/.npmrc` sets `legacy-peer-deps` with the reason recorded so `npm ci` stays reproducible.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `npm run build` (`tsc -b && vite build`) | Passed, 40 modules. |
| `npm run lint` (`oxlint`) | Passed. |
| `npm run format:check` | Passed, generated file excluded by `.prettierignore`. |
| `npm ci --dry-run` | Up to date, confirms the peer setting makes installs reproducible. |

## Critical dependency alert fixed (14 December 2026)

- The push reported one critical Dependabot alert. An OSV query over the pinned Python dependencies identified python-jose 3.5.0, advisory GHSA-3qf3-8w2g-rqmx, an algorithm confusion guard bypass with DER encoded public keys and no fixed release through 3.5.0. The application restricts decode to HS256, which is the documented mitigation, but staying on a library with an unpatched critical advisory is not acceptable.
- Replaced python-jose with PyJWT 2.15.1 in `app/auth.py` and `pyproject.toml`, uninstalled the old package and reran the suite. No code imported it except the session token path.
- PyJWT warned that the default 9 byte development secret is below the RFC 7518 HS256 minimum of 32 bytes. Production validation now rejects HMAC secrets shorter than 32 bytes for both `SECRET_KEY` and `SIGNING_KEY_SECRET`, and tests use a compliant key.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **399 passed**, 13.08 s, one upstream Starlette/httpx warning. |
| OSV query for PyJWT 2.15.1 | No known advisories. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 76 files formatted. |

## Vercel production deployment (14 December 2026)

- Redeployed both Vercel projects to production after the standards, POC and document intake work. API at https://mineassure-api.vercel.app, web at https://mineassure-web.vercel.app.
- The first API deployment returned 500 on /health and /ready. Runtime logs showed `ModuleNotFoundError: No module named cryptography` importing `app.main`. cryptography had only ever been installed transitively by python-jose, so removing jose exposed the undeclared dependency. It is now declared directly in both manifests, the fix was pushed and the API redeployed.
- Hosted verification after the fix. API /health returned 200 with environment production, /ready returned 200 ready. Web returned 200. A demo login as `admin@demo.local` succeeded and the dashboard reproduced invoiced **47200**, supported **34800**, unverified **7200** and quantified variance **5200**, matching the previously recorded demonstration.

This is the synthetic demonstration host. It is not a production release for customer data, and the release gates in the threat model still apply.

## Portable proof bundle v1 (14 December 2026)

- Added a versioned proof bundle that freezes one assurance decision with its invoice, contract version, attested evidence, four-number calculation and human decision, and proves the decision is a leaf of a signed RFC 9162 Merkle checkpoint. Specification at `docs/proof-bundle.md`, schema at `packages/proof-bundle/schema.json`, generator at `apps/api/app/proof_bundle.py`.
- The verifier is `packages/proof-bundle/verify.js`, dependency free, importing nothing from the application, and running unchanged in Node and in a browser. It uses WebCrypto for SHA-256 and ES256, RFC 8785 canonicalization, and the RFC 9162 inclusion algorithm. Trust enters only through a verifier-supplied JWKS, and a revoked key is rejected.
- Seven conformance vectors in `packages/proof-bundle/vectors`, a valid bundle, a tampered approved amount, a swapped contract version, a corrupted inclusion path, a revoked key, an expired checkpoint and an untrusted key. Regenerate with `scripts/build-proof-vectors.py`.
- The verifier states on every success what it does not prove, that the evidence is true, that the approver had authority, that the contract was effective, or that the key belongs to the named party.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `node packages/proof-bundle/verify.js --vectors packages/proof-bundle/vectors` | **7 of 7 PASS**, each vector produced its expected outcome. |
| Browser verifier through Playwright against a served `index.html` | Valid vector returned `valid true` with approved amount `30000.00`, tampered vector returned `PAYLOAD_MISMATCH`. |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **404 passed**, 33.31 s, one upstream Starlette/httpx warning. |
| `ruff check app tests`, `ruff format --check app tests` | Clean. |

Not established. No server endpoint emits a bundle from a live export yet, the generator is a library function. The payload does not carry the authorization chain, so the verifier cannot and does not claim the approver had authority. No third party has adopted the format and it is a specification candidate, not a standard.

## Proof bundle emission endpoint (14 December 2026)

- Added `GET /api/v1/approvals/{approval_id}/proof-bundle`, which emits a signed bundle for one persisted decision. The contract version, rate line and attested evidence come from the frozen run snapshot after its hash is verified, not from current rows, so a later contract revision cannot change what the bundle claims was used. The Merkle leaf is the audit event that recorded the approval, and the payload and checkpoint are signed with the approval's own signing key.
- The endpoint refuses with 409 on an untrusted run, a missing or revoked signing key, a line absent from the snapshot, or a missing decision event. It is scoped to the reader's organisation and site.
- `docs/openapi.json` and the generated TypeScript client were regenerated for the new route.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **406 passed**, 32.24 s, one upstream Starlette/httpx warning. |
| New API tests | 2, verifying the emitted bundle's JWS, checkpoint, inclusion path, leaf identity against the audit event, amounts and contract version, plus 401 and 403 scoping. |
| `npm run build`, `npm run format:check` | Passed. |

Still open. The payload does not carry the authorization chain. Historical key status at the checkpoint time is not supported. No third party has adopted the format.

## Authorization context in the proof bundle (14 December 2026)

- Approval audit events now record the actor role, the effective roles for the organisation and site, and that scope, at decision time. `effective_roles` applies the same null-site rule as authorization.
- The bundle copies that record into `decision.authorization` with the source event id. It is read from the signed event and never reconstructed from current membership, because a later role change would otherwise rewrite history. Approvals made before this change report `included` as false.
- The verifier surfaces the included flag and role, and rejects an authorization marked included without a role. Its stated limit is now narrower and still honest, it does not prove the recorded role was true or checked against an independent identity provider.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **406 passed**, 28.23 s, one upstream Starlette/httpx warning. |
| `node packages/proof-bundle/verify.js --vectors packages/proof-bundle/vectors` | **7 of 7 PASS** after vector regeneration. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 79 files formatted. |

Still open. Independent validation of the role against an identity provider needs customer OIDC. Historical key status remains a verifier input. No third party has adopted the format.

## Authorization binding and relied-on grant (14 December 2026)

- The authorization record now names the grant relied on, its scope and site, plus every grant that satisfied the requirement. A site-scoped grant is preferred over an organisation-wide one because it is the narrowest authority that explains the decision.
- The verifier now treats the source event id as a pointer to be checked, not trusted. It decodes the proven Merkle leaf and requires its id to equal `source_event_id`, and a recorded approval id to equal the decision's. A new vector, `08-authorization-source-mismatch`, has a valid signature and checkpoint but a proof for a different event, so only the binding check can catch it.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **407 passed**, 30.09 s, one upstream Starlette/httpx warning. |
| `node packages/proof-bundle/verify.js --vectors packages/proof-bundle/vectors` | **8 of 8 PASS**. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 79 files formatted. |

This removes a caveat from the bundle's stated limits, it is not a product milestone. The recorded role is still not independently proven, and the next real signal remains a paying pilot with measured investigator minutes and confirmed variance.

## Grant determinism and claim set (14 December 2026)

- The authorization record now carries the membership grant id. `matching_grants` is ordered by a total order, site scope before organisation scope, then grant id ascending, so the same logical decision cannot serialize two different arrays. A unit test asserts the order is independent of query order.
- The verifier enforces two invariants. `relied_on` is present exactly when `matching_grants` is non-empty, and the relied-on grant id is one of them. Vectors 09 and 10 are correctly signed bundles that violate each invariant.
- Bundle version negotiation is explicit. Only `1.0` is accepted and anything else fails `VERSION_UNSUPPORTED` before further parsing. Vector 11 covers a future version.
- The claim set is machine readable. `packages/proof-bundle/claims.js` defines stable claim ids, `schema.json` enumerates the same ids under `$defs.claimSet`, and `node verify.js --self-check` fails on drift. Verifier results return the ids rather than free prose.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **408 passed**, 30.89 s, one upstream Starlette/httpx warning. |
| `node packages/proof-bundle/verify.js --vectors packages/proof-bundle/vectors` | **11 of 11 PASS**. |
| `node packages/proof-bundle/verify.js --self-check` | PASS, claim ids match the schema. |
| `ruff check app tests`, `ruff format --check app tests` | Clean, 79 files formatted. |

## OpenID Connect login (14 December 2026)

- Added the production identity path as `apps/api/app/oidc.py` and three routes, `GET /auth/oidc/status`, `GET /auth/oidc/login` and `GET /auth/oidc/callback`. Record at `docs/identity.md`.
- Discovery follows the provider metadata, PKCE is S256 (RFC 7636), the state is an encrypted Fernet token with a 10 minute TTL carrying the verifier and nonce, and the ID token is validated for signature against the provider JWKS by `kid`, issuer, audience, expiry, issued-at, subject and nonce. The callback then maps the verified email to an existing active user with a membership and issues the ordinary session token. There is no auto-provisioning.
- MFA is the identity provider's responsibility and is not claimed here. SAML, SCIM, refresh tokens, single logout and customer provider interoperability remain open.
- Configuration rejects an issuer without a client id and redirect URI.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **419 passed**, 40.83 s, one upstream Starlette/httpx warning. |
| New OIDC tests | 11, using a local fake provider with a real RSA key and real token validation, covering success, tampered state, wrong nonce, audience, expiry, issuer, signing key, unknown and inactive accounts, configuration and state opacity. |
| OpenAPI and generated TypeScript client | Regenerated for the three routes. |
| Web build and format check | Passed. |

Still open. Customer identity provider validation, MFA configuration at that provider, SCIM provisioning and single logout.

## Composite tenant isolation constraints (14 December 2026)

- Migration `e1368262947c` adds two column unique constraints on the org-scoped parents (sites, contractors, contracts, invoices, reconciliation_runs, export_batches) and 14 composite foreign keys so a child row and its parent must share one organisation. Covered links include invoices to site, contract and contractor, work records to site and contract, runs to site and invoice, export batches to site and run, and cases, reversals and disputes to site.
- The constraints are declared in the SQLAlchemy models as well as the migration, so `alembic check` still reports no drift.
- Three tests write cross-tenant rows directly through the session, bypassing the application checks, and assert the database refuses each with the named constraint.
- Cost, each parent gains a two column unique index. That is the price of a guarantee that does not depend on application code.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **422 passed**, 33.13 s, one upstream Starlette/httpx warning. |
| `alembic upgrade head` then `alembic check` | Migration applied, **No new upgrade operations detected.** |
| New isolation tests | 3, all passing, each asserting the specific constraint name. |

Still open. Child tables without `org_id`, such as invoice lines, results, findings and approvals, are still protected only through their parent and RLS. Extending composite keys to them requires adding and backfilling tenant columns, which is a larger migration.

## Accessibility sweep across every screen (14 December 2026)

- Added `apps/web/tests/accessibility.spec.ts`, an axe sweep with the WCAG A and AA tags over the sign in screen at desktop and mobile, all eleven workspace screens at desktop, and Invoices, Approvals and Files at mobile. Mobile navigation opens the off canvas menu first, as a user must.
- The sweep found one real defect. The count chip on registers, `.count`, had a contrast ratio of **4.32:1** against its own background, below the 4.5:1 AA threshold for 10px text. It is now `#4f5a47`, measured at **6.35:1**.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `npx playwright test tests/accessibility.spec.ts` | **3 passed**, 56.3 s, zero WCAG A or AA violations across the swept screens. |
| `npm run lint`, `npm run format:check`, `npm run build` | Passed. |

Remaining. Automated axe checks do not replace a manual screen reader and keyboard audit, and the sweep runs against the synthetic demonstration data.

## Multi-currency support (14 December 2026)

- Added `apps/api/app/currencies.py` with USD, ZAR, AUD, AED, JPY and ZWG, each with its ISO 4217 minor-unit exponent. JPY is zero-decimal, the rest are two.
- Contracts accept a validated currency, revisions keep it, and invoices inherit it from the contract, so an invoice cannot disagree with the contract it is billed against. Unsupported codes are rejected with 422.
- The engine no longer requires USD. It requires a supported contract currency, quantizes payable amounts to that currency's exponent and treats a contract and invoice currency mismatch as unverified.
- Export and reversal minor units use the per-currency exponent. A yen approval of 2400 now exports as 2400, not 240000.
- The outcomes report and export batch output carry the real currency, and the web money formatter takes a currency argument with a minor-unit conversion for export totals.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **443 passed**, 42.40 s, one upstream Starlette/httpx warning. |
| New currency tests | 21, covering the six currencies in the engine, unsupported EUR, JPY zero-decimal rounding, the contract creation validation, and a JPY approval and export asserting `total_minor` 2400. |
| OpenAPI, generated TypeScript client, web build, lint and format | Regenerated, build passed, lint and format clean. |

Still open. Tax, minimums, standby, escalation, aggregate caps and foreign exchange remain unsupported. The 50,000 per-line authority limit has no FX conversion, so a cross-currency customer must define that policy. Some web screens still display USD by default where the row does not carry a currency.

## Rule outcome memory and the readiness meter (14 December 2026)

- Added `assurance_hypotheses` and `assurance_outcomes` (migration `e465d5a5ac99`) with composite tenant foreign keys and the `tenant_isolation` RLS policy on both, so the new tables inherit the same guarantee as the rest.
- A hypothesis states one rule belief with a baseline, an optional confidence and its rationale, and is versioned, a new version supersedes the old. An outcome is append-only evidence, supported, rejected or inconclusive, from an investigation, the corpus or a synthetic run.
- `GET /assurance/rule-health` returns per rule the baseline, outcome tally, observed supported rate, sample size and an advisory recommendation. Code never changes a stored confidence or a rule threshold, which mirrors AEHML's never automatic adaptation and ADR-004's rejected scalar score.
- Added `docs/production-readiness.md` and `scripts/production-readiness.py`, an explicitly weighted gate meter rather than a vibe.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| Benchmark before, `scripts/benchmark-rule-health.py` | Outcome ledger absent, outcome coverage **0 rules**, only finding counts from a 4.54 ms manual aggregation |
| Benchmark after, same script | Outcome coverage **7/7 rules**, 5,000 outcomes seeded and rolled back, rule health report median **2.85 ms** (runs 7.21, 2.85, 2.74) |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **450 passed**, 15.43 s, one upstream Starlette/httpx warning. |
| New assurance memory tests | 7, covering admin-only registration, aggregation, confidence untouched, recommendation change, supersession, cross-tenant denial, invalid values and the RLS policy presence |
| OpenAPI, generated TypeScript client, web build, lint and format | Regenerated and clean |
| Production readiness meter | **50 percent**, 7 done, 4 partial, 7 open of 18 gates |

The benchmark recommendation is illustrative of the mechanic, not evidence about a real rule, because the seeded outcomes are synthetic and evenly rejected. Real measurement needs real investigations.

## Observability and retention (14 December 2026)

- `/metrics` now serves the Prometheus text exposition format from `apps/api/app/metrics.py`, with request counters by method, route and status, and a latency histogram. Labels use the matched route template, never the raw path, so cardinality cannot be grown by a client. The previous JSON counters were replaced.
- Added a global exception handler. An unhandled error is logged with a traceback and request id, and the client receives an RFC 9457 500 with no internal detail.
- Added `app/services/retention.py` and `scripts/retention.py`, dry run by default, which deletes only completed job runs past their window. Failed and dead-letter jobs are kept as failure evidence, and audit events are never pruned because deleting one would invalidate every later Merkle checkpoint.
- Added `docs/observability.md` with proposed SLOs, the alert rules a deployment should wire, and the retention table.

| Check (14 December 2026, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **458 passed**, 16.85 s, one upstream Starlette/httpx warning. |
| New metrics and retention tests | 8, covering cumulative histogram buckets, label escaping, bounded route labels, the text endpoint, the error envelope without internals, and retention that spares recent, failed, dead-letter and queued jobs plus audit events. |
| OpenAPI, generated TypeScript client, web build, lint and format | Regenerated and clean. |
| Production readiness meter | **53 percent**, 7 done, 5 partial, 6 open of 18 gates. |

Still open. No external monitoring, paging, tracing or log aggregation is configured, and no SLA or recovery objective is agreed.

## GeoVision proposal and statutory scope sequencing (25 December 2026)

- The local stack was not running on the first verification attempt, so Alembic failed with a PostgreSQL connection timeout before any test result was claimed. The native startup script was then run, PostgreSQL and services became ready, and scripts/verify-local.ps1 passed on the current tree with Ruff and formatting clean, no Alembic drift, engine typing clean, **458 passed** with one upstream warning, and web lint and build passing on 40 modules.
- Hosted synthetic demonstration probes on the same date returned 200 for API health, API readiness and the web application, and a hosted AP analyst demo login request returned a token. No token value was recorded in repository documents.
- A collaboration proposal for Xuan-Ce Wang at GeoVision AI Mining was drafted at docs/pitch/xuance-wang-lyniai-proposal.md with a short email draft at docs/pitch/xuance-wang-email-draft.md. The draft is **not sent**, states no fee amount, asks for one joint shadow pilot, and includes the hosted AP analyst demo login only inside the draft email pending Tinotenda approval to send.
- A code based gap analysis at docs/research/mineassure-gap-analysis-lyniai-spec-2026-12-25.md compared the supplied exploration assurance specification with the actual models and engine. Statutory instruments, obligations registers, formal Contract Change Request and Clarification Request workflows, offline field capture and MiningClaw integration are recorded as missing, and variation pricing is recorded as a model with an engine placeholder rather than a priced workflow.
- ADR-007 at docs/ADRs/007-statutory-change-clarification-scope.md sequences those modules behind confirmed pilot project, jurisdiction, contract family and verifier gates. ADR-006 RFC terminology for Internet standards is preserved by spelling out the mining contract process names in user facing material.
- A guard claim audit at docs/research/lyniai-geovision-claim-audit-2026-12-25.md labels each external claim with its source from this session and lists cut claims including savings, traction, production readiness and the previously drafted USD 6,000 pilot amount. No application code changed in this documentation slice, because the purpose was to send an evidence based pilot proposal before building jurisdiction specific modules without a selected project.
- A stack fit recommendation at docs/research/lyniai-stack-fit-recommendation-2026-12-25.md proposes MineAssure as a standalone assurance sidecar for the pilot, because no webhook dispatcher or generic external reference model exists in the application code searched on 25 December 2026. The proposal and email draft gained a short stack fit boundary for the same reason. The portable proof bundle verifier returned **11 of 11 PASS** and a clean claim self check in this session, because the Node verifier was executed against the repository vectors.
- A six page decision pack was produced at docs/pitch/xuance-wang-lyniai-decision-pack.html and docs/pitch/xuance-wang-lyniai-decision-pack.pdf, because a short decision layer lets a founder forward the ask, evidence, limits and exit gate without reading the long proposal first. Text extraction verified **6 pages** with the demo address, forwardable note, sources, tier and responsibility labels and signature present, because an earlier pagination clipped the closing content and the final page was rebuilt as a dedicated next step page. The email draft was rewritten around the traction objection and calibrated fit questions, and a call sheet was added at docs/pitch/xuance-wang-call-sheet.md, because the live conversation needs the same evidence discipline under pressure. All three remain drafts pending Tinotenda approval to send.
- The deal was redesigned after message analysis at docs/research/xuance-deal-design-2026-12-25.md, because Xuan-Ce Wang described the next gate as assessing a practical basis for further discussion rather than approving a paid pilot. The proposal, email, call sheet and decision pack now stage the route as a fit call, then a capped no fee readiness sprint on one historical bundle under an evaluation letter, then a paid shadow pilot sponsored by the project or JV introduced by GeoVision. The regenerated decision pack PDF was text extraction verified at **6 pages** with the sprint and evaluation letter labels present, because the pack had to match the redesigned deal before any send.

## PRD v1 governance and statutory register build (25 December 2026)

- MineAssure_Product_Requirements_Document_v1.pdf was read in full and diffed against the current build. Phase 0 and most of Phase 1 were already present from the proof to pay core, while Phase 2 workflow governance and Phase 3 regulatory reference capability were missing, so this slice builds those two phases rather than rebuilding the assurance engine.
- Migration 0014 adds change_requests, clarification_requests, statutory_instruments and regulatory_obligations with composite tenant foreign keys, indexes and row level security policies. Source fields on statutory instruments are set at registration, amendments are new linked rows, and registering an amendment flags linked obligations for human impact review.
- Change requests enforce the PRD lifecycle from draft through review to distinct approval, and the implemented transition creates a linked approved variation and a new approved contract version with any affected work code rate delta applied. Draft and pending changes alter no baseline, and requester self approval is rejected.
- Clarification requests enforce assignment to a distinct user, response only by the assignee or a tenant administrator, and resolution by a reviewer distinct from the responder. A clarification changes no contract or amount by itself.
- Statutory applicability is recorded by an authorised reviewer with rationale, source verification is a separate administrator act, and obligations track evidence status without any compliant status. Every instrument response carries the disclaimer that applicability requires authorised professional review.
- The Governance workspace screen exposes change and clarification creation and transitions, statutory registration and applicability, amendment registration, obligation mapping and evidence updates. The site user directory endpoint was broadened from tenant administrator only to site read roles because assignment selectors need it, while outsider access remains denied.
- Verification reproduced on the current tree with scripts/verify-local.ps1 passing Ruff, formatting, Alembic upgrade and drift check, engine typing, **467 passed** in the PostgreSQL suite and web lint and build on 41 modules. Browser checks passed the accessibility sweep over every workspace screen at desktop and core screens at mobile, and the screenshot capture spec passed alone after a synthetic demo reset with Governance added to the capture list. An earlier full suite run failed only the screenshot capture because preceding pilot tests mutate the shared demo, which the screenshot spec itself requires to be freshly seeded.
- Still missing from PRD v1 and deliberately not claimed here are offline contractor field capture, AI contract and statutory extraction, an AI assistant, design partner integrations, notification delivery, paid amount tracking from a finance system, and any ingested statutory corpus. Those remain Phase 4 and Phase 5 work gated by a selected pilot project and jurisdiction.

## PRD v1 completion matrix and work package build (26 December 2026)

- A section by section completion matrix was recorded at docs/research/prd-v1-completion-matrix-2026-12-26.md, because fullest credible completion needs a truth record that separates Done, Partial and Missing behaviour from production release gates that no local build can close alone.
- Migration 0015 adds work_packages and field provenance columns on work_records. A work package carries contract, contractor, code, unit, planned quantity, planned dates, required evidence, named verifier and status, and list responses report recorded quantity, attested quantity and remaining planned quantity.
- Manual evidence creation now accepts an optional work package with contract, site and unit validation, plus location, equipment, operator, notes, source type, source system, source record and a paired GPS coordinate. Evidence reads derive quality labels from attestation status and source type, because a coordinate or contractor claim remains supporting evidence rather than proof of quantity.
- The Contracts workspace now renders work package planning and progress below the contract table, and the evidence registration form carries the new field provenance inputs. The Contracts screen was visually inspected as the preparer persona, because the panel sits below the existing contract table.
- Verification reproduced with scripts/verify-local.ps1 passing Ruff, formatting, Alembic upgrade and drift check, engine typing, **470 passed** and web lint and build on 42 modules. The accessibility spec passed all three runs including every workspace screen at desktop after the work package panel was added.
- Remaining PRD build order is recorded in the completion matrix as payment assurance report unification, executive dashboard measures tied to source events, governed units and pricing policies, governance attachments and notifications, statutory document storage, ingestion mapping for field provenance, one design partner integration, AI assistance with human confirmation, and production release gates. No hosted deployment was changed in this slice, so the hosted demonstration still does not show governance or work packages until a redeploy is approved.

## Payment assurance report unification and dashboard measures (26 December 2026)

- A unified payment assurance register now assesses every scoped invoice line with one PRD assessment status and one disposition derived from the current trusted run, finance approval, approved reversals, disputes and linked governance records. Lines without a current trusted run remain in coverage as insufficient evidence and awaiting evidence, because assessment denominators must not silently drop unassessed invoices.
- Reversals are reported as reversed amounts and net approved amounts rather than recoveries, because an approved reversal is an approval correction with a compensating export and no payment or credit receipt is modelled. Confirmed incorrect charges and credits or recoveries are returned as not tracked until authorised investigation and receipt events exist.
- Mathematical outcomes now use the invoice unit and currency quantum instead of assuming hours and two decimal places, and each line carries supported quantity, assessment status, disposition, reversed amount, reversals and dispute context. Report scope, assumptions, exclusions, data gaps and the non payment authorisation statement travel in both outcome and payment assurance responses.
- The dashboard now reports totals by currency, coverage denominators over all scoped lines, payment adjustments defined as invoiced minus approved on decided lines, reversed amounts, potential discrepancy kept separate from confirmed charges, and monthly trends by currency computed once per run. Open disputes now count unresolved dispute register records in open, evidence requested, under review and escalated states, with open cases reported separately.
- Verification reproduced with scripts/verify-local.ps1 passing Ruff, formatting, Alembic drift check, engine typing, **474 passed** and web lint and build on 42 modules. The accessibility spec passed all three runs after the overview measures panel landed, and the overview was visually inspected after two loading state null guard defects were found and fixed.

## Governed units, lifecycle and pricing policies (26 December 2026)

- Governed units now cover hour, day, shift, tonne, metre, cubic metre, sample and trip with dimension metadata and no conversion between units, because a rate in one unit must never price quantity in another by assumption.
- Evidence categories are now a governed registry covering operational, shift, equipment hour, drill log, sample dispatch, weighbridge, timesheet, dispatch, production, activity and finance records, and manual evidence validates the category while reads derive evidence quality from attestation and source type.
- Contract versions carry lifecycle states for draft, under review, active, suspended, expired and archived alongside the legacy approval status. Suspended, expired and archived versions are excluded from reconciliation selection, reactivation requires a distinct actor from the creator, and implemented governance changes create active versions carrying the prior tax basis.
- Explicit minimum quantity pricing applies only where selected on the rate line and attested evidence exists, capped by both invoiced quantity and contract cap and recorded with an informational R009 finding. Standby prices only as a separate explicit work code rate line with attested records under that code.
- Tax treatment is selected per contract version as none, inclusive or exclusive with a percentage rate. Decomposition into ex tax, tax and gross supported amounts is reporting only and does not change supported, approved or exported amounts, which remain on the invoice basis.
- Verification reproduced with scripts/verify-local.ps1 passing Ruff, formatting, Alembic upgrade and drift check, engine typing, **484 passed** and web lint and build on 42 modules. The accessibility spec passed all three runs after the contract and evidence forms gained the new governed fields.

## Governance attachments, notifications, approval policy and export (26 December 2026)

- Migration 0017 adds governance attachments, notifications and approval policies with tenant row level security, plus scan provenance columns on evidence files. Attachment bytes are scanned through the existing quarantine gate before object storage, infected or unscanned documents are refused without storage, and downloads carry RFC 9530 digest fields.
- Attachments can be uploaded to change requests, clarification requests, statutory instruments and regulatory obligations through multipart upload with category, five MiB limit and authored download checks. List and download routes scope through the linked governance entity, and audit records the attachment hash and scan status.
- In app notifications are generated for change submission to an assigned reviewer, approval pending to senior role holders, clarification required, decisions and implementation to the requester, clarification assignment, response and resolution, obligation assignment and statutory amendment impact review. Recipients can list, count and mark notifications read without access to another user inbox.
- Senior approval policy is configurable per site by amount and currency. Changes above the configured threshold, and currency mismatches against it, require a finance approver or tenant administrator distinct from the requester.
- Governance lists now support text search, and a JSON or CSV governance export carries change, clarification, statutory, obligation, attachment metadata and policy sections with explicit limitations for attachment bytes and legal interpretation.
- Verification reproduced with scripts/verify-local.ps1 passing Ruff, formatting, Alembic upgrade and drift check after a migration index correction, engine typing, **488 passed** and web lint and build on 42 modules. The accessibility spec passed all three runs after the notifications, policy, export and attachment controls landed, and the Governance screen was visually inspected with the notifications inbox rendered.
