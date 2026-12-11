# Vercel demonstration host with Neon and R2

Scope. This is a hosting path for the **synthetic demonstration only**. It is not a production deployment, it does not change the release gates in `implementation-status.md`, and it must never be pointed at a real mine, contractor or invoice.

Status of this document. A synthetic demonstration deployment was executed on 2026-12-11 against projects mineassure-api and mineassure-web in the nexus-agronomics team, with the Neon native integration connected to the API project and a private Blob store named mineassure-private connected in fra1. Production domains are mineassure-api.vercel.app and mineassure-web.vercel.app. Hosted checks passed for health, readiness, demo login, dashboard totals and a browser sign in with no page errors. Deployments were made with the Vercel CLI from the linked directories because the GitHub login connection has not been added on the Vercel account yet, so automatic deploys on push are not active until that one dashboard connection is completed. The steps below remain the checklist that produced this state and the route to reproduce it.

## What runs where, and why not entirely on Vercel

| Part | Runs on | Why |
| --- | --- | --- |
| Web client | Vercel static build | `apps/web` already builds to `dist` with SPA rewrites. |
| API | Vercel Functions | `apps/api/app/main.py` is the ASGI entrypoint, declared as `app.main:app` in `pyproject.toml`. Fluid compute allows 300 seconds and the 1,000 line benchmark is 11.85 seconds. |
| Database | Neon Postgres through the Vercel Marketplace native integration | The integration creates the Neon project and injects a pooled `DATABASE_URL` plus a direct `DATABASE_URL_UNPOOLED`. Billing stays on the Vercel invoice and preview deployments can receive their own Neon branch. |
| Uploaded file bytes | Private Vercel Blob store through the REST storage adapter | The Vercel filesystem is read only except `/tmp`, and `/tmp` is per instance and ephemeral, so `LocalStorage` loses uploads. Private access keeps invoice files behind the read write token. |
| Reconciliation worker | No durable worker. Inline drain on job poll, plus a daily cron backstop | Functions have no background process, and Vercel Cron on Hobby is once per day. The schedule in `apps/api/vercel.json` therefore uses a daily GET to the cron process path. |

Two consequences follow from the table and both matter for correctness, not just cost.

The database must use the **direct, unpooled** Neon connection string. The Neon integration injects that string as `DATABASE_URL_UNPOOLED`, while its `DATABASE_URL` value is pooled through PgBouncer. The API sets session level GUCs with `set_config(..., false)` to carry tenant context across commits inside one request. A transaction pooling endpoint can move a session between backend connections mid request and silently drop that context, so the deployed `DATABASE_URL` must be rebuilt from the unpooled host with the application role described in step 1.

The API must connect as `mineassure_app`, not the database owner. `app/main.py` fails startup in production when the connection is a superuser, has `BYPASSRLS`, owns `invoices`, or when RLS is not enabled. That check is the guard that stops a demo deployment from quietly losing tenant isolation.

## Prerequisites

- A Vercel account and two projects, one for the API and one for the web client.
- The Neon native integration installed on the API project, which creates the database in the provider region closest to the other linked services. Keep the function region `fra1` as configured and confirm the database region in the Neon console after installation.
- A private Vercel Blob store connected to the API project, created with `vercel blob create-store mineassure-private --access private` or through the dashboard Storage tab.
- The repository pushed to GitHub, because both Vercel projects build from the repository.
- Local Python environment `apps/api/.venv` for migrations.

## Step 1, Neon integration, migrations and the application role

Install the Neon integration on the API project from the Vercel Marketplace native integration flow and create a new Neon account for billing through Vercel, or connect an existing Neon organisation if one is preferred. The integration injects `DATABASE_URL` (pooled), `DATABASE_URL_UNPOOLED` (direct), `NEON_PROJECT_ID` and the `PG*` parts into the project environments selected during installation. Pull those values locally with `vercel env pull` inside the linked API project. The pulled file contains secrets and must stay out of git.

Create the application role with SQL through the Neon SQL editor or a local client connected with the unpooled owner string. SQL created roles do not receive the `neon_superuser` membership that console created roles receive, which keeps `mineassure_app` least privileged for the startup guard. Generate a long random password locally, never commit it, and run `CREATE ROLE mineassure_app WITH LOGIN PASSWORD '<generated>'` before migrations. Migration `0011` then sees the role already exists, skips creation and applies the grants and policies. If the role was created by the migration on an earlier attempt, set the password afterwards with `ALTER ROLE mineassure_app WITH LOGIN PASSWORD '<generated>'`.

Then run migrations as the owner from the repository root using the direct connection string. It looks like `postgresql://neondb_owner:PASSWORD@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require`.

```powershell
$env:DATABASE_URL = "postgresql+psycopg://neondb_owner:PASSWORD@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require"
$env:ENVIRONMENT = "development"
apps/api/.venv/Scripts/python.exe -m alembic upgrade head
```

Re-apply the table grant once after migrations, so any table created outside the three migrations that grant explicitly is still reachable.

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO mineassure_app;
GRANT USAGE ON SCHEMA public TO mineassure_app;
GRANT EXECUTE ON FUNCTION public.app_tenant_visible(text) TO mineassure_app;
```

Seed the synthetic fixture while the local process is still in development mode. `seed.py` refuses to run outside development and test, which is deliberate. The database does not remember the environment, so seeding from your machine is safe and the deployed app can still run production guards.

```powershell
apps/api/.venv/Scripts/python.exe seed.py
```

Expected counts for the seeded state, 4 invoices, 3 with current runs, one approved line only after a browser decision. See `docs/demo-walkthrough.md`.

## Step 2, API project on Vercel

New project, import the repository, root directory `apps/api`, and let Vercel detect FastAPI from `pyproject.toml`. The entrypoint is declared there as `app.main:app`, because detection by filename alone is ambiguous when the callable sits inside the `app` package. `apps/api/vercel.json` only pins the `fra1` region.

Do not add a rewrite that sends every path to a Python file. Vercel routes every request to the detected ASGI application under the framework preset, and a file path rewrite is the older pattern that turns every route into a 404.

Environment variables, all set for Production and Preview unless noted.

| Variable | Value |
| --- | --- |
| `APP_DATABASE_URL` | `postgresql+psycopg://mineassure_app:APP_PASSWORD@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require` built from the integration `DATABASE_URL_UNPOOLED` host so the app role and direct connection both hold. The config prefers this variable over `DATABASE_URL`, so the integration pooled variable stays untouched for migrations and operations. Set it for production. Preview deployments need their own branch role before this variable is set there. |
| `SECRET_KEY` | long random string |
| `SIGNING_KEY_SECRET` | different long random string, required to differ from `SECRET_KEY` |
| `ENVIRONMENT` | `production` |
| `ALLOW_DEMO_LOGIN` | `true` |
| `CORS_ORIGINS` | `https://<web-project>.vercel.app` |
| `WORKER_IN_PROCESS` | `false` |
| `WORKER_LAZY` | `true` |
| `CRON_SECRET` | long random string |
| `STORAGE_BACKEND` | `vercel` for the private Blob adapter. The older `s3` backend remains available for local MinIO or R2 use. |
| `BLOB_READ_WRITE_TOKEN` | Injected when the private Blob store is connected to the API project. Do not hand copy it into source. |
| `BLOB_STORE_ID` | Injected with the connected store, or derived from the token by the adapter when absent. |

`ALLOW_DEMO_LOGIN` is the one deliberate departure from the production posture. It permits password login only for accounts ending in `@demo.local`, and the API logs a warning at startup when it is on. Without it a production mode deployment has no way to sign in, because development login is hard disabled outside development and test. The bound is tested in `apps/api/tests/test_api.py`.

Deploy, then check `GET /health` and `GET /ready`. If every route returns 500, read the function log for the RLS startup assertion, which means `DATABASE_URL` is the owner role rather than `mineassure_app`.

## Step 3, web project on Vercel

New project, same repository, root directory `apps/web`. `apps/web/vercel.json` already sets the Vite build and the SPA rewrite. Add a build time variable.

| Variable | Value |
| --- | --- |
| `VITE_API_URL` | `https://<api-project>.vercel.app/api/v1` |

`VITE_API_URL` is baked into the bundle at build time, so change it, then redeploy. A wrong value fails at sign in, not at build.

## Step 4, close CORS

Set `CORS_ORIGINS` on the API to the exact web origin, no wildcard, no trailing slash, then redeploy the API. Credentialed CORS rejects wildcards.

## Step 5, reset between visitors

The demo fixture is stateful. Approval is immutable, export is final, and a second visitor meets a dead button. From your machine, against Neon, with the owner URL and development mode.

```powershell
$env:ENVIRONMENT = "development"
$env:DATABASE_URL = "postgresql+psycopg://neondb_owner:PASSWORD@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require"
apps/api/.venv/Scripts/python.exe scripts/reset-demo.py --yes
```

The script refuses to run in production, refuses to run as `mineassure_app`, and refuses to wipe a database that holds any organisation other than `org-demo`. Never expose it over HTTP.

## Step 6, smoke test the seven step flow

On a phone, on mobile data, not office wifi.

1. Sign in as `ap@demo.local` with `demo`.
2. Dashboard shows invoiced 47,200, supported 34,800, **variance 5,200**, unverified 7,200.
3. Open `ACME-2026-041`, run reconciliation, wait for completion. The totals must match step 2. Upload a small CSV through the Files workspace and reload, because persistence after reload is the Blob proof that serverless storage survived the request.
4. Open `ACME-2026-042`, confirm 2,400 reads as unverified and cannot be approved.
5. Sign in as `finance@demo.local`, approve a partial amount on a line, export.
6. Open the dispute screen, record a dispute, download the evidence bundle.
7. Reset with the script, reload, confirm the signature and the approval button are back in the opening state.

If step 3 hangs on running, the inline drain failed. Check the API log at warning level, because that failure is logged with a traceback rather than swallowed.

## Failure modes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Every route 500 after deploy | `DATABASE_URL` is the Neon owner role | Use `mineassure_app`, confirm RLS is enabled on `invoices` |
| Every route 404 | Entrypoint not detected | Confirm `[tool.vercel] entrypoint = "app.main:app"` in `apps/api/pyproject.toml` |
| `Cross tenant context` or empty lists | Pooled integration `DATABASE_URL` used by the app | Set `APP_DATABASE_URL` from `DATABASE_URL_UNPOOLED` with the `mineassure_app` role |
| Uploads vanish or 500 | `STORAGE_BACKEND` unset or local on serverless, or Blob store not connected | Set `vercel`, connect the private store and confirm the token variables exist in the deployment environment |
| Cron drain returns 401 | Vercel Cron Bearer secret does not match `CRON_SECRET` | Set one long random `CRON_SECRET` on the API project. Production returns 503 when the variable is absent |
| Sign in returns 403 | `ALLOW_DEMO_LOGIN` unset, or the email is not `@demo.local` | Set the flag, use the seeded accounts |
| Job stays on running | Inline drain raised | Read the warning log, retry, then fix the underlying error |
| Export download empty | Response body limit is 4.5 MB | Not reachable at this fixture size, but stream if exports grow |

## Not covered

No malware scanning, no signed private retrieval, no OIDC or MFA, no encrypted off site backup, no production SLA. `docs/threat-model.md` and `docs/security-deployment-runbook.md` still govern any use beyond synthetic demonstration. Preview deployments should not share the production Neon branch.
