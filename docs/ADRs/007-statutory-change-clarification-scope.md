# ADR-007 Statutory register and contract change scope sequencing

Date 25 December 2026. Owner Nexus Agronomics. Status accepted for internal planning and not an external commitment. Research record at docs/research/mineassure-gap-analysis-lyniai-spec-2026-12-25.md.

## Context

A detailed exploration assurance specification proposes a Zimbabwe mining statutory instruments library, a regulatory obligations and compliance register, formal change and clarification workflows, regulatory impact analysis and AI assisted contract and claim intelligence. The current codebase contains contracts, attested work records, invoice reconciliation, approvals, disputes, reversals, cases, a variation table with no pricing workflow, audit proof and CSV and JSON reporting. The codebase contains no statutory library, no obligations register, no offline field submission, no formal change or clarification workflow and no MiningClaw integration.

Xuan-Ce Wang has asked for current product capability, validated mining use cases or client traction, a specific complementarity opportunity, a collaboration model and success measurement. Internal records state no paying mining customer and no real client invoice processing. GeoVision public material describes projects in several jurisdictions, so no single project jurisdiction has been confirmed for a statutory register.

ADR-006 already uses RFC for Internet standards adopted by the platform. The new specification uses the same abbreviation for mining contract processes. A shared abbreviation across standards code and contract workflow documents creates a foreseeable misreading risk.

## Decision

MineAssure will sequence the proposed modules behind pilot evidence gates rather than building them as pre pilot P0 scope.

1. The GeoVision shadow pilot will be proposed only for the built proof to pay core, because that scope can be demonstrated and measured today without inventing a regulatory corpus or a field submission channel.
2. Contract Change Requests and Clarification Requests will be spelled out in full in user facing material, because the abbreviation RFC is already bound to Internet standards in ADR-006 and an ambiguous instruction can reach a contract baseline.
3. A formal change workflow will be designed after the pilot selects a contract family, because entitled extra work needs quantity, cost, time and technical impact fields whose meaning depends on that contract form. No clarification may change scope, cost or time by itself, because a response that alters entitlement must pass through an approved change and a new contract version.
4. A statutory instruments register will be built only for a confirmed project jurisdiction with an authoritative source and a named human verifier, because applicability, repeal and amendment status are legal determinations that software must present with provenance and must never assert as a compliance conclusion.
5. Regulatory impact analysis will flag potentially affected projects, contracts and obligations for human review, because flagging preserves the distinction between a searchable record and a legal opinion.
6. AI statutory interpretation, conversational project assistance and direct MiningClaw integration remain post pilot options, because none of them is required to test whether contractor claim assurance saves investigator time or produces determined variance on one closed period.

## Alternatives rejected

Building a Zimbabwe statutory library before the pilot is rejected, because the selected GeoVision project and jurisdiction are unconfirmed and a wrong jurisdiction library would consume the pilot window while creating legal exposure from unverified applicability.

Treating cases, disputes and the variation table as the requested change and clarification workflows is rejected, because the current variation table has no approval workflow into pricing and cases carry no baseline, impact or entitlement semantics.

Bundling offline contractor submission into the first pilot is rejected, because device, identity, GPS permission and connectivity facts do not exist until a field project is selected, and offline synchronization built ahead of those facts would be architecture without a user.

Allowing custom free text units is rejected, because quantity and rate units must match under a governed conversion policy before any amount can be determined, and an unmatched unit must stay unverified rather than be priced by assumption.

## Consequences

The external proposal to GeoVision stays limited to demonstrated capability plus a gated post pilot direction, because Xuan-Ce can test every present claim in the hosted synthetic demonstration or in a walkthrough. Post pilot module names may be discussed as direction, because a roadmap honestly labelled as unbuilt creates a design conversation without pretending to be a product.

The first engineering slice after pilot selection should formalise change and clarification around contract baselines that already exist, because approved variations are the only lawful path from extra field work to a payable rate in the current financial semantics. That slice needs golden tests proving that a draft variation prices nothing, an approved variation creates a new effective version, a clarification links to a change without altering entitlement, and a superseded baseline remains reproducible for earlier service dates.

A statutory register slice needs a different acceptance shape, because test data must include amended and repealed instruments, conflicting sources and unverified records that remain visibly unverified. Deadline alerts may notify a named owner, because notification is an operational prompt and is not a finding that an obligation was met or missed.

Feature work before the pilot proposal is sent remains frozen at the verified core, because the binding constraint recorded in the production readiness document is external validation through a measured pilot rather than another unmeasured module.

## Follow ups

1. Confirm pilot project, jurisdiction, contract family, attester and finance approver through the fit call proposed to Xuan-Ce.
2. Design the Contract Change Request and Clarification Request slice with baseline versioning, impact fields, approval separation and golden tests before any migration is written.
3. Name the authoritative statutory source and human verifier for the selected jurisdiction before any instrument is ingested, and record source plus effective date plus amendment status plus verification status on every suggested obligation.
4. Decide governed units for the selected work family, including sampling or trenching units if the pilot family is not drilling by the metre.
5. Reassess offline field capture only after a contractor submission role and device reality are confirmed by the pilot project.

## Addendum after PRD v1 build direction

Date 25 December 2026. MineAssure Product Requirements Document v1 was supplied by Tinotenda and the missing Phase 2 and Phase 3 platform capability was then built in migration 0014 and the governance router. This addendum supersedes the sequencing deferral for platform capability only. Change requests, clarification requests, the statutory instrument register and regulatory obligations now exist with role separation, optimistic revision checks, audit history and an implemented change path that creates a new approved contract version. No statutory corpus was ingested and no instrument applicability was assessed from this build, because jurisdiction, authoritative source and named legal verifier remain pilot selection facts. Offline field capture, AI extraction and design partner integrations remain unbuilt and gated as recorded in the PRD roadmap.
