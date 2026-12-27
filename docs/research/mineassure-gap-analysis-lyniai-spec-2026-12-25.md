# MineAssure gap analysis against the exploration assurance specification

Date 25 December 2026. Owner Nexus Agronomics. Status internal decision record. Method code and model inspection in this repository, current screenshots in docs/screenshots, verification run in this session, and public GeoVision sources accessed on 25 December 2026.

## Verdict

The core proof to pay engine exists and was verified today, because the local verification script passed with **458 tests passed** and a clean web build. The wider specification in the user supplied exploration assurance document is only partly built, because contracts, attested work records, deterministic reconciliation, human approval, approved only export and audit proof exist while work packages as entities, contractor offline field capture, retention and deduction policy, paid amount tracking, statutory instruments, formal change and clarification workflows, AI contract intelligence and MiningClaw integration do not.

Sending Xuan-Ce Wang a shadow pilot proposal for the built core is defensible today. Promising the wider specification as current capability or as first pilot scope would not be defensible, because those modules have no code, no tests and no confirmed project jurisdiction behind them.

## Module A contract and scope management

Built means effective dated approved contract versions, rate lines by work code and unit, contractors, sites, draft revision workflow, CSV and XLSX contract adjacent ingestion, and document extraction with human mapping for staged files.

Partial means contract documents can enter the files workspace and extracted tables can be mapped by a person, because the implemented path is generic document intake and not semantic contract clause extraction into scope, milestones, retention, advances or deductions.

Missing means formal work packages with planned quantity, expected dates, named verifier and required evidence per package, because the current model prices work through contract rate lines and work codes rather than through a WorkPackage entity.

Missing means retention, advance payment and deduction calculation, because financial semantics place tax, retention and related policy outside the supported pilot until a customer policy is implemented and tested.

Custom units are not free text in the current engine, because only governed units hour, tonne and metre are supported and unsupported units are rejected at contract creation. A drilling, sampling or trenching pilot therefore needs a governed unit and conversion decision in the pilot scope, because deterministic pricing fails when a quantity unit and a rate unit cannot be compared exactly.

## Module B work packages and operational records

Built means WorkRecord entries with contractor, contract, work code, work reference, quantity, unit, service date, status and an optional evidence file, plus independent attestation by a different user.

Partial means web screens are responsive on mobile, because the captured overview and login screenshots render correctly at mobile width and the browser accessibility sweep passed. Responsive pages do not equal offline first field capture, because no local queue, conflict handling or synchronization state exists in the application code.

Missing means contractor self service daily submission from a mobile form with equipment, personnel, location and photo capture per record, because contractor is currently a business record and partner access is read only rather than a contractor field submission role with offline sync.

Missing means GPS capture, because the WorkRecord model carries no coordinate fields and location therefore cannot be used as payment evidence in the current pilot. The specification correctly treats a photograph or a coordinate as supporting evidence rather than proof, so any future capture must feed attestation and must never auto verify a quantity.

## Module C evidence and verification

Built means attestation separation, rejected and unattested states that keep amounts unverified, evidence allocations that cannot be consumed twice, hash frozen reconciliation inputs, findings, cases, comments, disputes and immutable audit events.

Partial means the lifecycle vocabulary is narrower than the specification, because WorkRecord status centres on imported, attested and rejected while review queues and correction resubmission states are handled through cases, disputes and record revisions rather than through the full submitted to verified lifecycle named in the specification.

Missing means multi attachment evidence bundles per work record with contractor and site acknowledgement as a single workflow, because the current model links one evidence file to a work record and the dispute bundle covers an invoiced line rather than a field record submission pack.

## Module D payment claim reconciliation

Built means invoice import, line linking through reconciliation runs, Decimal pricing in supported currencies, rules R001 to R008, allocation conflict detection, suspected duplicate candidates with no quantified amount, quantified variance counted once, unverified amounts separated by reason, partial human approval and approved only export.

Partial means approved variations are represented in the data model, because a ContractVariation table exists with draft and approved status and a rate delta. The engine still carries a placeholder comment for variation pricing and no approved variation workflow was found that changes a contract baseline, so no variation amount may be claimed as priced capability.

Missing means advances, retention, tax and deduction handling in payable arithmetic, because those policies are outside the supported semantics and a pilot contract that includes them must either scope them out in writing or fund the policy slice before ingestion.

The specification example with 420 verified metres at a USD 50 rate is illustrative arithmetic of the same shape as the built engine, because supported amount follows verified quantity multiplied by the approved rate. MineAssure must keep claimed, supported and approved as separate amounts, because collapsing them would erase the distinction the customer is paying to see.

## Module E payment approval and authorization

Built means distinct finance approval within a per line authority, stale run rejection, separation from preparer and attester, partial approval, reversal control with dual control options, and export of the immutable approved decision snapshot.

Missing means amount paid tracking, because the platform deliberately initiates no payments and an approved export is not evidence that cash moved. A dashboard figure labelled paid would therefore need a separately evidenced payment record from the project finance system, because approval and settlement are different events.

## Module F project financial visibility

Built means dashboard totals for invoiced, provisionally supported, unverified, quantified variance and approved amounts, with site selection and drill through to invoice workbench and outcomes. The mobile overview screenshot captured on the synthetic demo shows invoiced **USD 47,200.00**, provisionally supported **USD 34,800.00**, unverified **USD 7,200.00** and quantified variance **USD 5,200.00** across the seeded invoices.

Partial means contract value, remaining approved commitment, verified work value as a standalone management figure, claims awaiting verification ageing and disputed exposure are not presented as the specification dashboard set. Those figures can be derived only where the underlying contract, claim and dispute records exist, because a dashboard cannot invent a commitment baseline that the pilot scope never recorded.

## Module G audit trail and reporting

Built means append only audit events, Merkle checkpoints with inclusion and consistency proofs, signed proof bundles for approvals, dispute evidence bundles in JSON, outcome reports in CSV and JSON, and export batches with hash verification.

Partial means reporting is machine readable and review oriented rather than a PDF and Excel management report suite, because the current outputs favour exact downstream checking over presentation documents. A pilot can accept CSV and JSON packs for finance review, because a polished PDF generated before the underlying register is accepted would only present unapproved figures more attractively.

## AI capabilities and LYNAI integration

Missing means AI contract intelligence, AI claim anomaly detection as a model, evidence completeness prediction, expenditure trend intelligence and a conversational project assistant answering from records, because current anomaly detection is deterministic rules R001 to R008 and document intake is extraction plus human mapping.

Built means a versioned REST API with OpenAPI and a generated TypeScript client, because those assets exist for future integration. No MiningClaw, GeoVision, ERP, AVA or telemetry connector exists, because no integration code or credentials were found and the pilot operating documents state that no connector is connected.

An integration must remain post pilot for the reason given in the specification itself, because building a direct connection before Xuan-Ce confirms the system and data shape would spend the pilot budget on an interface to an unknown counterpart. The shadow pilot needs only controlled exports with stable identifiers, because that proves the assurance value before either party pays for synchronization.

## Statutory instruments, change requests and clarification requests

Missing means a statutory instruments library, applicability mapping, obligations register, compliance deadlines, evidence register for permits and regulatory alerts, because a code search found no statutory, compliance or obligations model in the application.

Missing means formal Contract Change Request and Clarification Request workflows, because cases, comments, disputes, reversals and a variation table exist as adjacent foundations while no workflow enforces the required sequence from original baseline through reason, quantity, cost, time and technical impact to approval and a revised baseline.

Terminology needs a decision, because RFC in this repository already means Internet standards in ADR-006 while the new specification uses the same abbreviation for mining contract change and clarification processes. User facing names should therefore spell out Contract Change Request and Clarification Request, because a shared abbreviation in code, documents and sales material would eventually produce a wrong instruction with legal or financial effect.

## Recommended sequence

Gate 0 is the honest shadow pilot proposal for the built core, because Xuan-Ce asked for current capability, validated traction and a concrete collaboration model and the core demo can answer the first and third points today while the second point remains an explicit zero. No new feature is required before that proposal is sent, because the pilot itself is the instrument that will reveal jurisdiction, contract family, attester availability and whether a statutory register is needed at all.

Gate 1 is a formal change and clarification slice scoped to the selected pilot contract, because approved changes are the mechanism by which extra metres become payable and clarifications are the mechanism by which field ambiguity is resolved without silently changing scope. The acceptance shape is already clear from the specification and adds no regulatory interpretation, because a clarification must never change cost or scope by itself and only an approved change linked to a new contract version may change entitlement.

Gate 2 is a jurisdiction specific obligations register only after a real project confirms the jurisdiction, the authoritative source and a named human verifier, because a statutory library built before those answers would be a document store guessing at law across Zimbabwe, Australia and other project countries. Every instrument would need source, effective date, amendment and repeal status and verification state, and impact analysis would flag affected projects and contracts for human review rather than declaring any project compliant.

Offline field capture belongs behind the same project gate, because remote connectivity, device ownership, GPS permission and contractor identity decide the design and none of those facts exists until a field pilot is selected. Building offline sync before a contractor submission workflow exists would optimise a channel that the pilot may never use.

## Risks if the wider specification is promised now

Legal risk rises because a compliance register that presents stale, repealed or wrongly scoped instruments as applicable can mislead a project into a false position, and only a named verifier with an authoritative source can carry that claim.

Schedule risk rises because the statutory library, obligations register, change workflow, clarification workflow, offline submission and AI modules are each larger than the remaining pilot proposal task, and building them in that order would postpone the customer measurement that the production readiness record already identifies as the binding constraint.

Credibility risk rises with Xuan-Ce specifically, because he asked for validated use cases in plain terms and a feature list that the running demo cannot show would answer a direct evidence question with a roadmap.

Complexity risk rises because custom units, paid amounts, retention arithmetic and statutory impact flags all touch money or entitlement, and each needs golden tests and policy decisions before code rather than after a sale.
