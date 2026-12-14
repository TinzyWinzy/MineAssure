"""Print the production readiness meter from explicit gate statuses.

A percentage is a communication device, not a certification. Each gate is
an engineering judgment with its evidence named, and done, partial and
open are weighted 1, 0.5 and 0 with equal weight. The weighting is
arbitrary on purpose, no gate hides another.
"""

GATES = [
    (
        "Reconciliation correctness",
        "done",
        "88-scenario corpus, persisted API corpus, 450 API tests",
    ),
    (
        "Amount conservation and immutable snapshots",
        "done",
        "conservation invariant, frozen run hashes, stale approval rejection",
    ),
    (
        "Portable proof and independent verifier",
        "done",
        "proof bundle v1, 11 vectors, dependency-free browser and Node verifier",
    ),
    (
        "Tenant isolation",
        "done",
        "RLS, composite foreign keys, adversarial cross-tenant tests",
    ),
    (
        "Password and dependency security",
        "done",
        "Argon2id, PyJWT migration, OSV checked, critical advisory removed",
    ),
    (
        "Document quarantine and extraction",
        "done",
        "fail-closed gate, real Defender scan, text PDF, scanned PDF via pdfium, OCR, pixel limits",
    ),
    (
        "Rule outcome memory",
        "done",
        "hypothesis and outcome ledger with rule health advice, never auto-tuning",
    ),
    (
        "Identity integration",
        "partial",
        "OIDC with PKCE and validated ID tokens, tested against a fake provider, no customer IdP",
    ),
    (
        "OCR accuracy on real invoices",
        "partial",
        "word error rate harness exists, only a synthetic render measured at 0.0",
    ),
    (
        "Backup and recovery",
        "partial",
        "local restore rehearsal passed, no scheduled off-site backups or measured RPO",
    ),
    (
        "Accessibility",
        "partial",
        "automated axe sweep over every screen, no manual screen reader audit",
    ),
    (
        "Observability and retention",
        "partial",
        "Prometheus metrics, unhandled error envelope, 90 day job retention, no external monitoring, paging or SLA",
    ),
    ("Independent security review", "open", "not commissioned"),
    (
        "Customer pilot and measured baseline",
        "open",
        "no customer authorization, no measured investigator minutes or confirmed variance",
    ),
    (
        "Payments, ERP and pricing breadth",
        "open",
        "out of pilot scope, needs customer policy and licensed partners",
    ),
    ("Hosted CI", "open", "GitHub Actions billing locked"),
    ("Load and soak testing", "open", "persistence benchmark only, no soak"),
    ("Full backend type checking", "open", "mypy clean only on the pure engine"),
]

WEIGHT = {"done": 1.0, "partial": 0.5, "open": 0.0}
WIDTH = 24


def main() -> None:
    score = sum(WEIGHT[status] for _, status, _ in GATES) / len(GATES)
    filled = round(score * WIDTH)
    bar = "#" * filled + "-" * (WIDTH - filled)
    counts = {
        state: sum(1 for _, status, _ in GATES if status == state)
        for state in WEIGHT
    }
    print(
        f"[{bar}] {score:.0%} to production readiness "
        f"({counts['done']} done, {counts['partial']} partial, "
        f"{counts['open']} open of {len(GATES)})"
    )
    print()
    print(f"{'Gate':<45} {'Status':<8} Evidence")
    for name, status, evidence in GATES:
        print(f"{name:<45} {status:<8} {evidence}")


if __name__ == "__main__":
    main()
