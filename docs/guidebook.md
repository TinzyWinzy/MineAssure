# MineAssure guidebook

For pilot users of the synthetic demonstration, an AP analyst, operations verifier, finance approver, auditor or tenant administrator. Every record shown is synthetic. Amounts are illustrative, not a customer result.

All screenshots were captured from the running application on 26 December 2026 against the seeded demonstration data. Regenerate them with `npx playwright test tests/screenshots.spec.ts` from `apps/web` after `scripts/reset-demo.py --yes`. Where a screenshot and the running behaviour differ, the application and `docs/openapi.json` are the authority, not this guidebook.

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

![Sign in](screenshots/login-desktop.png)

The sign in card takes an email address and a password. Demonstration accounts use password `demo` and the seeded emails from the README, for example `ap@demo.local`. Development login is refused outside an explicit development or bounded demonstration configuration, so a production deployment has no password shortcut. A customer deployment signs in through its own identity provider instead, see `docs/identity.md`.

![Sign in on a phone](screenshots/login-mobile.png)

The same card at a phone viewport.

### The workspace

![Workspace overview](screenshots/overview-desktop.png)

The overview is the assurance chain in one place. The top row carries the four totals for the selected site. The invoice workbench lists the current assessment per invoice, so an invoice appears once, not once per run. The right panel explains the chain, from effective contract terms and hourly rates, to eligible amount review, to proof before approval.

![Workspace on a phone](screenshots/overview-mobile.png)

The same workspace on a phone, which matters for site staff away from a desk.

### Invoices

![Invoice register](screenshots/invoices-desktop.png)

Every invoice for the site with its contractor, status and invoiced total. Details and edit actions open the record, and the same screen is where a new invoice is added or imported.

### Reviewing one invoice

![Invoice review](screenshots/invoice-desktop.png)

The review screen shows the submitted line, the invoice rate and amount, the work reference and the service date. The evidence panel is the heart of the product. It names the rule set and run version, shows provisionally supported, unverified and variance, and labels each block with its meaning, the submitted invoice, the independent work record, and what still requires further evidence. The action row runs reconciliation and opens the full calculation with source references.

![Invoice review as finance](screenshots/invoice-finance-desktop.png)

The same invoice seen by a finance approver, where the approval controls appear only for an eligible amount and never above the supported total.

Read it in this order. First, is the evidence present and independent. Second, do the rates match an approved effective contract version. Third, are the quantities attested. Only then does the amount mean anything.

### Importing files

![Files workspace](screenshots/files-desktop.png)

The Files workspace processes input files, validates their associations and offers the ingestion output for download. A staged file is not yet data. It is previewed with its detected headers, a human maps each required field to a source column, validation parses every row into typed fields, and an atomic commit creates records only from rows that passed. The original file, its checksum and the processed and error outputs remain for audit, and a tenant administrator can purge the original bytes while the checksum and lineage remain.

A spreadsheet from a company is never trusted as typed input. Mapping connects the right numbers to the right fields, and validation stops the wrong ones before they reach the engine. PDF and image documents enter through the same path after a fail-closed quarantine gate, with PDF text extraction or OCR producing the table that is mapped. See `docs/document-intake.md`.

### Exceptions and disputes

![Exceptions](screenshots/exceptions-desktop.png)

Exceptions is the queue of findings that need a person. A finding opens a case, and a case carries comments and linked records.

![Disputes](screenshots/disputes-desktop.png)

Disputes records a contractor disagreement against one invoice line and keeps the register. It states plainly that it does not change an approved amount. AP can move a dispute to review, and finance alone resolves, escalates or withdraws it, with a reason required.

### Payment assurance

![Payment assurance register](screenshots/payment-assurance-desktop.png)

Payment Assurance unifies the lifecycle into one disposition per invoice line. Every assessed line gets exactly one assessment status (`supported_with_exceptions`, `insufficient_supporting_evidence`) and one payable disposition (`accepted`, `adjusted`, `disputed`, `awaiting_evidence`, `credited_or_recovered`, `unresolved`).

The top panel is the disposition register: invoiced, supported, unverified, approved, reversed and net approved amounts per line. The coverage panel reports the denominators across all scoped lines, including unassessed ones, so the percentages cannot be inflated by omitting work. The status panel counts lines by disposition, and the limits panel states plainly that MineAssure does not authorise payment: approved amounts are reviewed costs and payment remains external. A planned work package quantity never prices a line; only attested evidence under an approved effective contract governs the supported amount.

### Approvals and exports

![Approvals](screenshots/approvals-desktop.png)

The decision history records every immutable approval and its snapshot, run version, amount and reason.

![Exports](screenshots/exports-desktop.png)

Exports lists the batches of approved decisions. An export is idempotent, hashed, scoped to its creator, and repeats the frozen decision rather than a live recalculation.

### Audit

![Audit](screenshots/audit-desktop.png)

The audit trail is append-only, searchable, and lists each event with its action, actor, time and entity id. An auditor or tenant administrator can also sign a Merkle checkpoint of the log through the API and prove that a specific event is included without exposing the rest. The tree, the signed checkpoint and the inclusion and consistency proofs use RFC 9162, RFC 8785 and RFC 7515.

### Contracts, contractors and evidence

![Contracts](screenshots/contracts-desktop.png)

Contracts holds terms, rate lines and immutable versions. A revision is drafted and approved, never edited in place, and reconciliation selects the version effective on the service date.

![Contractors](screenshots/contractors-desktop.png)

The contractor register for the site.

![Evidence](screenshots/evidence-desktop.png)

Evidence records the work claimed by the contractor, and an operations verifier attests it independently. Unattested evidence supports nothing.

### Settings

![Settings](screenshots/settings-desktop.png)

Settings covers your identity, the sites you can reach and the pilot boundaries. An administrator provisions sites and users here, and a revoked grant takes effect on the next request rather than at token expiry.

## Common tasks

1. **Bring in an invoice or evidence file.** Files, choose invoice or evidence, select the contract, upload, map the columns, validate, then commit. The template downloads show the expected columns.
2. **Reconcile.** Open the invoice and run reconciliation. Read the evidence panel before the amount.
3. **Investigate.** A finding or exception opens a case. Record comments and link the evidence you checked.
4. **Approve.** A finance approver decides an eligible amount. The reason, amount and run version are frozen with the decision.
5. **Export.** Create an export batch for a run. It is idempotent, hashed and downloadable only within the scope that created it.
6. **Dispute.** AP records a contractor dispute against a line. Finance resolves it, and the resolution never changes an approved amount by itself.
7. **Audit.** Review the append-only events, and pin a signed checkpoint if you need cryptographic proof of the log state.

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
