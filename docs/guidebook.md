# MineAssure guidebook

For pilot users of the synthetic demonstration, an AP analyst, operations verifier, finance approver, auditor or tenant administrator. Every record shown is synthetic. Amounts are illustrative, not a customer result.

The screenshots date from 27 October 2026, the first committed interface. The product has moved on since, so a screen may show an older rule set version or lack a newer screen such as disputes, audit checkpoints or document intake. Where a screenshot and the current behaviour differ, the running application and `docs/openapi.json` are the authority, not this guidebook.

## What MineAssure does

It compares a contractor invoice against two independent things, the approved contract terms and the attested record of work actually done. For each invoice line it decides how much is supported, how much is unverified and how much is a quantified variance. A human then approves an eligible amount, and an immutable export carries only what was approved.

The point is not to reject invoices. It is to make every payable decision explainable, line by line, with the source of every number reachable.

## Who uses it

| Role | Typical work |
| --- | --- |
| Tenant administrator | Sites, users, roles, file policy |
| Contract preparer and approver | Contract terms, rate lines, versions |
| Operations verifier | Attesting that work was done |
| AP analyst | Invoice intake, investigation, disputes |
| Finance approver | Approving eligible amounts, resolving disputes |
| Auditor | Read-only review of runs, decisions and audit history |
| Partner | Read-only scoped access |

Separation of duties is enforced. A preparer cannot approve, and a finance decision cannot be made by the person who created the run.

## The four numbers on every screen

| Number | Meaning |
| --- | --- |
| Invoiced | Invoice quantity times invoice rate |
| Provisionally supported | Amount backed by attested eligible evidence at the approved contract rate |
| Unverified | Amount whose support cannot be determined because evidence, authorization or matching is missing or conflicting. It is not a proven overcharge |
| Quantified variance | One nonnegative comparison of billed against supported. Rule warnings are never summed into it |

In the demonstration fixture, 160 hours invoiced at 250 dollars is 40,000 dollars, 145 attested hours at the approved 240 dollars is 34,800 dollars, and the variance is 5,200 dollars once, even though both a rate rule and a quantity rule fire.

## Walkthrough

### Sign in

![Sign in screen](screenshots/login-desktop.png)

The sign in card takes an email address and a password. Demonstration accounts use password `demo` and the seeded emails from the README, for example `ap@demo.local`. Development login is refused outside an explicit development or bounded demonstration configuration, so a production deployment has no password shortcut.

### The workspace

![Workspace overview](screenshots/overview-desktop.png)

The overview is the assurance chain in one place. The top row carries the four totals for the selected site. The invoice workbench lists the current assessment per invoice, so an invoice appears once, not once per run. The right panel explains the chain, from effective contract terms and hourly rates, to eligible amount review, to proof before approval. The left navigation reaches Contracts, Invoices, Exceptions, Approvals, Exports, Audit and Settings, and each screen is scoped to one organisation and site.

### Reviewing one invoice

![Invoice review](screenshots/invoice-desktop.png)

The invoice review screen shows the submitted line, the invoice rate and the invoiced amount, the work reference and the service date. The evidence panel below is the heart of the product. It names the rule set and run version, shows provisionally supported, unverified and variance, and labels each block with its meaning, the submitted invoice, the independent work record, and what still requires further evidence. The action row offers the reconciliation run and the link to the full calculation and source references.

Read it in this order. First, is the evidence present and independent. Second, do the rates match an approved effective contract version. Third, are the quantities attested. Only then does the amount mean anything.

### Importing files

![Files workspace and ingestion outcomes](screenshots/file-ingestion-outcomes.png)

The Files workspace processes input files, validates their associations and offers the ingestion output for download. A staged file is not yet data. It is previewed with its detected headers, then a human maps each required field to a source column, then validation parses every row into typed fields. Rows that fail are rejected with the row number and field, and an atomic commit creates records only from the rows that passed. The original file, its checksum and the processed and error outputs remain available for audit, and a tenant administrator can purge the original bytes while the checksum and lineage remain.

An XLSX or CSV that arrives from a company is never trusted as typed input. The mapping step is where the right numbers are connected to the right fields, and validation is where the wrong ones are stopped before they reach the engine.

### Waiting for the background assessment

![Assessment queued](screenshots/native-invoice-desktop.png)

Reconciliation runs as a durable background job. The screen states that the assessment is queued and that the worker will process it. The run is scoped, claimed once, retried a bounded number of times and recorded, so a slow job and a stuck job are distinguishable.

### Approval

![Partially approved](screenshots/native-approved-desktop.png)

After a decision the screen reads partially approved, and the run version has advanced. An approval is an immutable snapshot, bound to the run version and the amount. A stale version cannot be approved, and an approval can never exceed the supported amount while any unverified portion remains. The export carries the approved decision, not a live recalculation.

### On a phone

![Mobile overview](screenshots/native-overview-mobile.png)

The same workspace at a phone viewport, which matters for site staff away from a desk.

## Common tasks

1. **Bring in an invoice or evidence file.** Files, choose invoice or evidence, select the contract, upload, map the columns, validate, then commit. The template downloads show the expected columns.
2. **Reconcile.** Open the invoice and run reconciliation. Read the evidence panel before the amount.
3. **Investigate.** A finding or exception opens a case. Record comments and link the evidence you checked.
4. **Approve.** A finance approver decides an eligible amount. The reason, amount and run version are frozen with the decision.
5. **Export.** Create an export batch for a run. It is idempotent, hashed and downloadable only within the scope that created it.
6. **Dispute.** AP records a contractor dispute against a line, finance alone resolves, escalates or withdraws it, and the resolution never changes an approved amount by itself.
7. **Audit.** The Audit screen lists append-only events. A tenant administrator or auditor can also sign a Merkle checkpoint of the audit log and prove a specific event is included without exposing the rest.

## What the pilot does not do

- It does not pay anyone. There is no payment, ERP or planning integration.
- It does not support tax, standby, minimums, escalation or currencies other than USD on the supported policy.
- It does not use real customer data, and no production identity provider is connected.
- It does not claim regulatory compliance or independent security certification.

## Where to go next

- `README.md` for running the demonstration.
- `docs/operating-workflows.md` for the exact screens and controls.
- `docs/import-schema.md` for file formats and limits.
- `docs/financial-semantics.md` for what each amount means.
- `docs/document-intake.md` for PDF and OCR intake and its quarantine gate.
- `docs/threat-model.md` for the release gates before customer data.
