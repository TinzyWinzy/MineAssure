# MineAssure

Mining contractor invoice assurance for Nexus Agronomics. Compare invoices with approved hourly contracts and attested work, investigate exceptions, record distinct human approvals and export approved costs with provenance. All included fixtures are synthetic.

Release status: local demonstration under verification. See [implementation status](docs/implementation-status.md) for actual checks and outstanding gates. Production identity, private document handling and customer deployment approval are required before using client data.

## Run the synthetic demo

Use the native Windows setup in [local development](docs/local-development.md). After installing the documented Python, Node and PostgreSQL dependencies, run from this directory:

```powershell
pwsh -File scripts/start-local.ps1
```

This starts a project-local PostgreSQL instance, applies migrations, seeds the demonstration and starts API, reconciliation worker and web. No external service or real customer account is needed. Ports are bound to loopback. Docker is optional and bypassed in the current workflow.

- App: [localhost:5173](http://localhost:5173)
- API/OpenAPI: [localhost:8000/docs](http://localhost:8000/docs)
- Database readiness: [localhost:8000/ready](http://localhost:8000/ready)

Inspect `.local/*-error.log` for startup problems. Verify with `pwsh -File scripts/verify-local.ps1` and stop with `pwsh -File scripts/stop-local.ps1`; database files remain. Native credentials are generated into ignored `.local/config.json`. The native database listens on port 55432. The retained Compose configuration is an optional alternative and has not been verified in this revision.

## Development-only personas

Password for all synthetic accounts: `demo`. Login is restricted to development configuration. Do not expose these credentials or this Compose environment to a public network.

| Email | Role |
| --- | --- |
| `admin@demo.local` | Tenant administrator |
| `preparer@demo.local` | Contract preparer |
| `approver@demo.local` | Contract approver |
| `verifier@demo.local` | Operations verifier |
| `verifier2@demo.local` | Independent operations verifier |
| `ap@demo.local` | AP analyst |
| `finance@demo.local` | Finance approver |
| `auditor@demo.local` | Auditor |
| `partner@demo.local` | Partner read-only |

The seed organization is `org-demo`, site `site-1`, contractor `ctr-1`, contract `contract-1`, work code `EQ-HIRE`, USD $240/hour. Roles are distinct; an administrator account does not substitute for a finance decision.

## Demonstration flow

Use [the walkthrough](docs/demo-walkthrough.md) and [UAT checklist](docs/UAT-checklist.md). A screenshot guidebook for pilot users is at [docs/guidebook.md](docs/guidebook.md). The central fixture is 160 hours at $250 = $40,000 invoiced versus 145 independently attested hours at $240 = $34,800 provisionally supported. Quantified variance is $5,200 once. A separate missing-evidence invoice remains $2,400 unverified and cannot be approved as supported.

Sample CSVs and their limits are documented in [import schema](docs/import-schema.md). API clients can inspect exact endpoint schemas through OpenAPI. The Files workspace supports staged CSV/XLSX upload, column mapping, preview, validation, atomic ingestion and downloadable source/processed/error outputs (2 MiB / 500 rows). A tenant administrator can purge original file bytes after import while checksum and lineage remain; see [data classification](docs/data-classification.md). Large asynchronous ingestion and document quarantine remain outstanding. See [operating workflows](docs/operating-workflows.md) for CRUD, associations and mathematical outcomes.

## Develop and verify locally

The existing Python virtual environment is at `apps/api/.venv` on this checkout. For a fresh environment, create a Python 3.12+ virtual environment, activate it, then install the API with development dependencies:

```sh
cd apps/api
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# POSIX shell: source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m alembic upgrade head
python seed.py
python -m uvicorn app.main:app --reload --port 8000
```

Use a disposable PostgreSQL database and set `DATABASE_URL` before running tests; the local default targets `mineassure` on port 5432. Never run tests against customer or production data. In another terminal:

```sh
cd apps/web
npm ci
npm run dev
```

Checks:

```sh
# apps/api with the Python environment active
python -m pytest -q
python -m ruff check .
python -m alembic check
# apps/web
npm run lint
npm run build
```

Read CI and the implementation-status report for the test database setup and any checks not yet executed. Tests on SQLite alone do not establish PostgreSQL allocation locking behavior.

## Formatting, hooks and CI

Formatting is enforced so diffs stay small and reviewable.

```bash
# apps/web
npm run format        # rewrite
npm run format:check  # verify (used by CI)
```

Enable the versioned pre-commit hook once per clone. It blocks commits containing
unformatted web or Python changes:

```bash
git config core.hooksPath .githooks
```

CI (`.github/workflows/ci.yml`) runs on every push and pull request:

- **web** — `oxlint`, `prettier --check`, `vite build`
- **api** — `ruff check`, `ruff format --check`
- **api-tests** — `pytest` against a PostgreSQL 16 service container

## Free-tier deployment (Koyeb + Cloudflare Pages + Neon)

A Vercel demonstration host is documented in [docs/deployment-vercel.md](docs/deployment-vercel.md). A synthetic deployment was executed on that path using the Neon native integration and a private Vercel Blob store, with reconciliation drained inline because functions have no durable worker. The staged import path still persists uploaded bytes in Neon for the current 2 MiB pilot limit, while the Blob adapter behind the storage interface is proven against the connected store and ready for that wiring step.

For a synthetic demo only: free Koyeb instances are not production-grade and have no backups.
The API runs the job worker in-process because Koyeb's free instance cannot be a Worker Service.

1. **Database — Neon.** Create a project in `eu-central-1` (Frankfurt) and copy the **direct**
   (unpooled) connection string. Migrate from your machine:

   ```powershell
   $env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require"
   cd apps/api
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe seed.py   # optional synthetic demo data
   ```

2. **API — Koyeb.** Create a Web Service from this repository. Set the build context / work
   directory to `apps/api` and the Dockerfile to `Dockerfile` (the image expects that context),
   instance type `free`, region `fra` (Frankfurt), port `8000`, and an HTTP health check on
   `/ready`. Set:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Neon direct URL, `sslmode=require` |
   | `SECRET_KEY` | long random string |
   | `SIGNING_KEY_SECRET` | different long random string (required; must differ from `SECRET_KEY`) |
   | `ENVIRONMENT` | `production` |
   | `CORS_ORIGINS` | `https://<project>.pages.dev` |
   | `WORKER_IN_PROCESS` | `true` |
   | `WORKER_POLL_SECONDS` | `15` |

3. **Web — Cloudflare Pages.** Root directory `apps/web`, build command
   `npm ci && npm run build`, output directory `dist`. Set
   `VITE_API_URL=https://<service>.koyeb.app/api/v1` as a build-time variable, then rebuild:
   Vite bakes it into the bundle.

4. **CORS.** After Pages assigns its URL, set `CORS_ORIGINS` to that exact origin and redeploy
   the API. Wildcards are not valid with credentialed CORS.

5. **Smoke test.** `GET /health` and `GET /ready` on the API, then sign in, upload a file, and
   confirm the queued reconciliation job completes. A cold start can take up to a minute.

### Option: deploy a prebuilt image

Every push to `main` publishes `ghcr.io/<owner>/mineassure-api:latest` and
`ghcr.io/<owner>/mineassure-api:sha-<sha>` after lint and tests pass. In Koyeb, choose
**Docker image** instead of building from source, and use the `sha-` tag for reproducible
deploys. Make the package public (GitHub → Packages → `mineassure-api` → Settings → Change
visibility) or add a Koyeb registry credential with `read:packages`.

## Repository guide

```text
apps/api/          FastAPI, deterministic engine, policy, persistence, migrations, seed, tests
apps/web/          React + TypeScript interface
apps/worker/       Worker usage; implementation shares apps/api/app/worker.py
docs/             Source PRD/SAD, decisions, financial semantics, threat model, UAT, examples
scripts/          Windows demo startup and non-destructive backup/restore rehearsal
docker-compose.yml  Local synthetic stack
```

[Financial semantics](docs/financial-semantics.md) explains the amount categories. [Threat model](docs/threat-model.md) and [deployment runbook](docs/security-deployment-runbook.md) list required production controls and backup procedure. The [requirements matrix](docs/requirements-test-matrix.md) records traceability and remaining limitations. No ERP, payment, Anaplan or mine telemetry integration is connected.
