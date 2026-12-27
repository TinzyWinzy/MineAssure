# Observability and retention

Date 2026-12-14. Owner Nexus Agronomics. Status, API-side instrument and retention implemented, external monitoring and paging not configured.

## What ships now

- **Prometheus metrics** at `/metrics` in the text exposition format, dependency free. Counters by method, route and status, and a latency histogram with sum and count per route. Labels use the matched route template, never the raw path, so a client cannot grow memory by requesting random URLs. In production `METRICS_TOKEN` is required and `/metrics` checks `X-Metrics-Token`, because route labels are not tenant scoped.
- **Structured request logs**, one JSON line per request with request id, method, path, status and duration.
- **Request ids** returned as `X-Request-ID` and included in every problem-details error body.
- **Unhandled errors** are logged with a traceback and the request id, and the client receives an RFC 9457 500 with no internal detail.
- **Health and readiness** at `/health` and `/ready`, the latter checking the database.

## Service objectives

These are engineering targets for a pilot, proposed rather than agreed with a customer.

| Objective | Target | Why |
| --- | --- | --- |
| API availability | 99.5 percent monthly | The pilot serves one site, downtime should be visible and brief |
| Read p95 latency | under 1 second | Investigators abandon screens that lag |
| Reconciliation p95 | under 5 seconds for a 100 line invoice | The benchmark measured 1,000 persisted lines at 11.8 seconds on a laptop |
| Server error rate | under 1 percent | A 500 on a financial screen destroys trust faster than slowness |
| Worker queue age | oldest queued job under 5 minutes | A stuck assessment looks like an approval that never appears |

## Alert rules

No alerting backend is configured, these are the rules a deployment should wire.

| Alert | Condition | Why |
| --- | --- | --- |
| High error rate | 5xx ratio over 1 percent for 5 minutes | The first symptom of a bad deploy |
| Latency regression | read p95 over 2 seconds for 10 minutes | Twice the objective, sustained |
| Not ready | `/ready` failing for 2 minutes | Database or configuration is down |
| Worker backlog | oldest queued job over 5 minutes, or dead-letter count increasing | Silent reconciliation failure |
| Rate limiting | 429 ratio over 5 percent for 10 minutes | Either abuse or a client retry bug |
| Disk or backup | last successful backup older than 24 hours | Recovery depends on it |

## Retention

| Data | Policy | Why |
| --- | --- | --- |
| Audit events | Never pruned. Archive only | They are the Merkle log. Deleting one invalidates every later checkpoint |
| Completed job runs | Deleted after 90 days by `scripts/retention.py`, dry run by default | Operational noise with no financial meaning |
| Failed and dead-letter jobs | Kept | They are evidence of failures that may still need investigation |
| Imported original bytes | Purgeable by a tenant administrator after import, checksum and lineage retained | Data minimisation without losing provenance |
| Approved decisions and exports | Kept with the financial record | They are the payable evidence |
| Request logs | Host platform retention | Vercel log retention is bounded and configured by the plan |
| Backups | Encrypted, off site, policy set by the customer | Not yet scheduled in this deployment |

Run retention deliberately.

```powershell
apps\api\.venv\Scripts\python.exe scripts\retention.py --days 90
apps\api\.venv\Scripts\python.exe scripts\retention.py --days 90 --apply
```

## What is not there

- No external monitoring, paging or on-call rotation.
- No distributed tracing.
- No log aggregation or long-term search beyond the host platform.
- No alerting backend, the rules above are documentation until one is configured.
- No measured recovery objectives, a restore rehearsal exists but no RPO or RTO is agreed.
