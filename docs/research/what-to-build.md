# What to build next, MineAssure problem and capability recommendation

Date 2026-12-07. Owner Nexus Agronomics. Status internal. This recommendation is derived from the literature review and the ontology graphs. It is a hypothesis until a paying pilot validates it.

## Verdict

Own one problem, the payable proof gap for mining contractor invoices. Do not become a mining AI platform, a fleet system or a generic AP tool. The mine already has operational systems and an ERP. What it does not have is a reproducible, evidence linked answer to the question, why is this contractor line payable, and can we defend that answer in a dispute.

The buyer is the mine finance controller or CFO, with the contract administrator and operations verifier as daily users. The contractor is a participant, not the first payer.

## The problem to own

A contractor invoice arrives with hours, tonnes or metres, a rate and a service period. The mine has a contract with versions, variations and caps. Operations has shift records, telemetry and tickets. Finance must decide what to pay. Today that decision is assembled from spreadsheets, email and the contractor own measurements. When the number is challenged, nobody can reproduce the path from claim to payment without weeks of archaeology.

That is P11 in the problem graph, manual reconciliation, feeding P1, P2, P3, P5, P14 and P15. It is the problem where money, control and defensibility meet. It is also the problem the existing product already addresses better than a dashboard would.

## Why this problem and not a broader mining AI play

1. The evidence says cost overruns are systemic and contractor performance is a recurring cause (S1, S2, S7). The pain is real and recurring monthly.
2. Mining systems do not interoperate (S3, S4). A layer that reconciles across them has a reason to exist even when each system works.
3. Digital transformation has not delivered productivity gains in mining (S3). A buyer will not pay for another AI claim. A buyer will pay for a defensible number.
4. Contractor services are a material cost pool (S15). The assured amount per site is large enough to support a real price.
5. Disputes are large and evidence driven (S10, S11). The party with contemporaneous, attested records holds the stronger position.
6. The product already implements the hard controls, contract versions, attestation, allocation, deterministic rules, separation of duties, signed exports (C2 to C12). The gap is distribution and data access, not another model.

## Ranked build sequence

| Rank | Build | Problems served | Why now | Exit criterion |
| --- | --- | --- | --- | --- |
| 1 | Close the pilot security and correctness gates from the engineering review | P14, P15 | A mine will not share invoices or contracts without PostgreSQL RLS, production identity, private document handling, backup and restore, and a measured performance result. | G1 to G3 evidence recorded in the requirements matrix, restore rehearsal passed. |
| 2 | AVA or telemetry read only ingestion, export first, API second | P2, P4, P9 | The discovery call named data access as the next step. Without an operational feed the product is manual CSV assurance. Do it only with written commercial permission from the data owner. | One real or synthetic export ingested end to end with allocation and a reproducible run. |
| 3 | ERP and AP invoice intake, CSV first then API | P3, P11 | Invoices live in the ERP. Re-keying is friction and a source of duplicates. Read only is enough. | Invoice and line import with fingerprint and duplicate detection against the ERP extract. |
| 4 | Pricing models beyond hourly hire, tonne hauled and metres drilled first, then standby and minimums | P2, P6 | One contract model limits the addressable market. Drilling and haulage are where the largest contractor spend sits (S9, S15). | Golden cases for each model, including depth bands, standby reasons and rate versions. |
| 5 | Dispute evidence pack | P13, P15 | It reuses the run snapshot, findings, case and audit trail. It is the output a mine can hand to legal or a contractor. | One pack that reproduces every disputed line from claim to evidence to decision. |
| 6 | Contract onboarding extraction with mandatory human confirmation | P1, P5 | Bespoke contracts are an onboarding bottleneck. AI is assistive only, per the SAD. | Extracted rate lines accepted, corrected or rejected line by line, with the original preserved. |
| 7 | Contractor portal | P8, P13 | Useful once a mine wants shared evidence. It changes the sales motion and should wait for a pilot customer. | A contractor sees verified quantities without seeing mine confidential data. |
| 8 | Benchmark analytics | P1, P6 | Needs many contracts and sites to mean anything. Building it early produces a chart with no sample. | At least 30 contracts across sites before the metric is published. |

## What not to build

- Payments, bank integration or ERP write back. The product decides payable amounts, it does not move money.
- Autonomous approval or fraud accusation. The SAD and the invariants forbid it, and a finance controller will not buy it.
- Fleet dispatch, safety, fatigue or production monitoring. AVA and the mine own that layer. Compete with the data source and the partnership dies.
- A generic AP automation suite. That market is served and it does not understand work codes, rate cards or attested shift records.
- An AI contract chatbot as the headline. It is a feature, not the product.

## Commercial hypothesis

The current PRD range of USD 12,000 to 18,000 is an unvalidated hypothesis. A more defensible structure is a paid pilot at a fixed fee with a pre agreed measurement, followed by an annual subscription tied to assured spend or sites. Do not quote a price before the baseline is known. Do not sell savings that have not been measured.

## Validation plan

1. Interview five mine finance controllers, two contract administrators and two contractors across surface and underground operations. Ask for monthly contractor spend, invoice count, dispute count, close time, who investigates and what one dispute costs.
2. Ask each for one redacted contract, one invoice batch and one evidence extract. The data access answer decides whether a pilot is possible.
3. Define the pilot baseline before any deployment. Exception count, dispute days, close days, unverified amount and recoverable variance.
4. Run one site, one contract family, one currency. Publish the measured result, including a zero or negative result.
5. Only then price.

## Self deception audit

| Risk | Why it could be false | What would settle it |
| --- | --- | --- |
| AVA will bring customers | AVA is an operations vendor, not the payer. Interest in data is not a purchase order. | A joint customer meeting with a mine that commits data access. |
| AI contract extraction is the wedge | Bespoke contracts need legal review, and extraction without confirmation is unsafe. | Measured onboarding hours saved per contract. |
| The savings are obvious | Potential exposure is not recovered cash. No public study measures mining invoice error rates. | A pilot that reconciles a real invoice batch against attested work. |
| One pricing model is enough | Different mining methods use different units and rate structures. | Customer discovery and two golden pricing models. |
| Mines will adopt quickly | Security review and procurement are slow, and client data needs authorization. | A signed pilot agreement with a data protection annex. |
| The contractor should pay | Contractors want transparency, but the mine controls payment and the evidence. | Interview evidence from both sides. |

## Open decisions

- Who owns the operational evidence feed, the mine or the contractor.
- Whether the pilot is hosted by the mine, by MineAssure, or in a shared region.
- Which pricing model the first customer actually uses.
- Whether 163 Solutions or AVA is a channel or only a partner.
- The data retention and partner access rules before any client data enters the system.
