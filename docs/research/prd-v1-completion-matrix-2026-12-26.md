# PRD v1 completion matrix

Date 26 December 2026. Owner Nexus Agronomics. Status internal build truth record. Source MineAssure_Product_Requirements_Document_v1.pdf supplied in the repository root. Labels mean Done for implemented and PostgreSQL tested behaviour in this repository, Partial for implemented behaviour that does not yet cover the full PRD wording, and Missing for capability with no implementation.

## Phase 0 foundation

Done covers tenant and site isolation with row level security and composite parent constraints, server derived identity and scoped roles, append only audit events, evidence provenance on imports, Alembic migrations and reproducible reconciliation snapshots, because those controls are exercised by the backend suite on PostgreSQL.

Partial covers production identity and operational readiness, because the OpenID Connect client path is tested against a fake provider and no customer provider, external monitoring service or hosted continuous integration run validates the current tree.

## Phase 1 core assurance

Contract intelligence is Partial. Done covers contractors, effective dated contract versions, governed units without conversion, currencies, caps, explicit minimum pricing, tax basis decomposition, separate work code standby pricing at engine level, and lifecycle states from draft and under review through active, suspended, expired and archived, because contracts price reconciliation history without later edits rewriting prior runs and suspended terms no longer select. Partial covers structured clause capture, multi rate line creation in the user interface for standby code contracts, and pricing behaviour for retention, escalation and complex variations, because those policies need a pilot contract form before they can be implemented without inventing customer terms.

Multi source evidence reconciliation is Partial. Done covers staged CSV and XLSX ingestion with mapping, preview, validation, atomic commit, source bytes and checksum lineage, plus manual evidence with work package link, location, equipment, operator, notes, source type, source system, source record and optional GPS pair, because field provenance now travels with attested quantities. Partial covers configurable evidence categories as governed reference data and ingestion mapping for the new field provenance columns, because manual and API capture supports the fields today while the file wizard still maps the original required columns.

Work packages are Done for planning and progress tracking. A package carries code, contract, contractor, unit, planned quantity, planned dates, required evidence, named verifier and status, and list responses report recorded and attested quantities with remaining planned quantity, because planned scope now has a durable object instead of only a work code string. Work package planned quantity does not price or cap an invoice in the engine, because the approved contract rate line and attested evidence still govern supported amounts.

Financial leakage detection is Done for deterministic rules R001 to R008 and suspected duplicate candidates, because rate, quantity, duplicate, date, conflict, variation, document gap and cap findings are explainable from frozen inputs. Partial covers a dedicated outlier rule and standby charge pricing, because anomaly language in the PRD requires a configured baseline and limitation statement that the current rule set does not yet publish.

Payment assurance reporting is Done for the unified report and disposition derivation. The payment assurance endpoint assesses every scoped invoice line with one PRD assessment status and one disposition derived from trusted run results, finance approvals, approved reversals, disputes and linked governance records, because separate workflow fragments cannot govern a payable amount. Lines without a current trusted run stay in the register as insufficient evidence and awaiting evidence, because coverage denominators must include unassessed lines. Credited or recovered remains unmodelled rather than derived from reversals, because no payment or credit receipt exists in the system and a reversal is an approval correction.

Executive dashboard is Done for measures the current event model can support honestly. Scoped totals are now grouped by currency with coverage denominators, payment adjustments defined as invoiced minus approved on decided lines, reversed amounts reported separately from recoveries, potential discrepancy kept distinct from confirmed charges, and monthly trends by currency, because the overview must not inflate alerts into confirmed loss or cash. Confirmed incorrect charges and credits or recoveries remain explicitly not tracked until authorised investigation and payment receipt events exist to support them.

## Phase 2 workflow governance

Request for Change is Done for the core lifecycle. Draft, submitted, completeness check, technical and commercial review, clarification required, approval pending, approved or rejected, implemented and verified closed states are enforced with optimistic revisions and audit history. Implementation by a distinct actor creates a linked approved variation and a new approved contract version, because an approved change must alter future pricing without rewriting history.

Request for Clarification is Done for the core lifecycle. Assignment to a distinct user, response only by the assignee or a tenant administrator, review or challenge, resolution by a reviewer distinct from the responder, escalation and closure are enforced with audit history, because the question itself must never amend entitlement.

Done covers in app notifications for assignment, response, decision and impact review events, configurable senior approval thresholds by amount and currency for change requests, quarantined file attachments stored through object storage with scan provenance and authorised download, governance list search, and JSON and CSV governance export packs, because workflow routing now has custody, awareness and evidence movement controls. Partial covers approval routing beyond the change threshold rule and notification delivery channels beyond the in app inbox, because email or push delivery and role matrix design need a customer communication policy.

## Phase 3 regulatory reference

Statutory instrument register is Done for reference management mechanics. Registration preserves title, number, year, authority, enabling act, dates, status, verification state, source URL or file reference, retrieval time, language, document version, tags and amendment lineage, because source provenance is the control that prevents a register becoming folklore. Amendment registration leaves the prior row untouched and flags linked obligations for human impact review, because superseded law must remain traceable for historical periods.

Applicability review is Done as a human recorded assessment with reviewer, rationale and timestamp across not assessed, under review, considered applicable, considered not applicable and requires legal review states, because the PRD forbids automated legal conclusions.

Obligation mapping is Done for provision summaries, owners, site, activity, contractor, asset reference, required evidence, review frequency, due date, evidence status and impact review flags, because a reviewer can trace an instrument provision to operational evidence responsibility. Partial covers immutable source document storage through the platform file layer, deadline notification delivery, and automatic identification of affected contracts beyond obligation flagging, because the current register stores source references and human review flags rather than hosted legal documents or alert dispatch.

No statutory corpus is loaded. That absence is deliberate, because jurisdiction, authoritative source and legal verifier must be confirmed for a real project before any instrument is treated as applicable.

## Phase 4 design partner integration

Missing covers ERP, fleet, dispatch, weighbridge, production and document repository connectors. Done covers the integration preconditions of versioned REST routes, authenticated tenant scoping, OpenAPI generation, staged file exchange, documented templates and export artifacts, because a design partner interface can now be built against a stable contract without inventing a counterpart system today.

## Phase 5 intelligence and external assurance

Partial covers deterministic document extraction for text PDF and OCR images with human mapping, rule outcome memory with advisory health, proof bundles with an independent verifier and scoped dispute bundles, because machine assistance exists today without AI inventing payable amounts. Missing covers AI contract clause extraction into controlled fields, AI anomaly summaries with linked evidence, a conversational project assistant and partner API delivery of signed assurance statements, because each one needs a customer data shape and human confirmation workflow beyond the current extraction and mapping gate.

## Security and production readiness

Done in code covers tenant and site isolation at application and database layers, least privilege scoped roles, separation of duties on material decisions, append only and cryptographically checkpointed audit, quarantine before extraction, Argon2id password hashing with legacy verification, signed downloads and digest fields, local backup and restore rehearsal, retention for completed jobs and Prometheus style metrics.

Partial covers identity integration, malware scanning on non Windows deployments, accessibility assurance beyond automated sweeps, observability beyond local metrics and backup scheduling beyond local rehearsal, because each partial gate needs a customer environment or external service to validate it.

Missing for a legitimately sellable production release covers customer identity provider validation with MFA configuration, independent security review, hosted continuous integration evidence, load and soak measurement, off site scheduled backups with measured recovery objectives, incident response rehearsal, customer data residency and retention terms, and a paying pilot baseline. The product code contains no mock calculation path and demonstration data sits in a separate synthetic tenant with production login guards, but those facts do not convert a synthetic pilot into a production system for customer money.

## PRD acceptance criteria status

A contract holding versioned rates with effective dates and reproducible historical assessments is Done. File import with validation errors and row lineage to the original batch is Done. Discrepancy display with claimed and supported values, calculation, rule and evidence references is Done. Separation of potential discrepancy from confirmed charges, adjustments and recoveries is Done in reporting vocabulary and semantics, with confirmed charges and recoveries explicitly not tracked until source events exist. Assurance report scope, coverage, limitations, disposition and non payment authorisation language is Done across the unified payment assurance report and mathematical outcomes report. Change control protecting the approved baseline until distinct approval and implementation is Done. Clarification lifecycle without silent contract amendment is Done. Statutory source, version and verification preservation with human applicability is Done. Cross tenant and cross site denial through user interface, API and direct object reference is Done for permissioned routes. Attributable timestamps on material creates, edits, approvals, rejections, exports and permission changes are Done through audit events.

## Remaining build order for fullest credible completion

1. Statutory source document storage with immutable versions, deadline surfacing and impact review tasks from amendments to obligations, contracts and assurance findings.
2. Ingestion mapping for work package and field provenance columns, contractor field submission design, and offline capture only after a field pilot confirms devices and connectivity.
3. One design partner integration chosen from measured pilot evidence, followed by AI extraction and summaries with human confirmation gates.
4. Production release gates in parallel with the first customer deployment, covering identity provider validation, hosted continuous integration, off site recovery rehearsal, monitoring, load measurement and independent security review.
