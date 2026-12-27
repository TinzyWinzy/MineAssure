# MineAssure stack fit recommendation for GeoVision

Date 25 December 2026. Owner Nexus Agronomics. Status internal recommendation and proposal input. Method LinkedIn thread supplied by Tinotenda, public GeoVision sources accessed on 25 December 2026, MineAssure code inspection and proof bundle verifier run in this session.

## Verdict

MineAssure should be proposed as a standalone assurance sidecar beside the GeoVision stack for the shadow pilot, because a standalone pilot needs no MiningClaw access, no API credential, no shared login and no integration build before the record shape is proven. Integration should follow only after the pilot proves that contractor claim assurance produces a usable register on one closed period, because then both parties know which records exist, who owns them and which identifiers are stable.

Xuan-Ce Wang did not declare proven complementarity in the supplied thread. He said the systems may have complementary applications and then asked for current capability, validated traction, a specific opportunity, a collaboration model and success measurement. The proposal should therefore present stack fit as a designed boundary to test with him, because treating a conditional statement as an agreed architecture would misstate the conversation he actually opened.

## What can and cannot be said about their stack today

Public GeoVision material describes exploration targeting, geological data products, drillhole recommendations, auditable decision evidence chains and a MiningClaw closed beta covering ASX intelligence, mineral rights information and autonomous research workflows. No public source inspected in this session describes the internal system that holds a selected project contractor contracts, daily drilling records, invoices or payment approvals. MineAssure must therefore design for an unknown project record landscape, because a pilot that assumes a drillhole database API exists could fail before assurance value is even tested.

The unknowns are not a weakness in the proposal when they are asked directly. They become the fit call agenda, because one project owner can state in minutes whether records live in spreadsheets, a drillhole database, an accounting package or MiningClaw itself.

## MineAssure integration surface that exists today

MineAssure operates as a standalone tenant and site scoped web application with staged CSV and XLSX ingestion, human column mapping, validation, atomic commit and downloadable source, processed and error outputs. That surface fits a closed period pilot immediately, because the project supplies exports it already produces and no live connector is required.

MineAssure exposes a versioned REST API under /api/v1 with OpenAPI generation and a generated TypeScript client, because API consumers and future integrators need a stable contract rather than screen driven data entry. The application code contains no webhook dispatcher and no generic external reference model, because a search for webhook, external_ref and external_id returned no matches in the application code. Outbound event delivery is therefore a future design item, because claiming a callback interface today would be false.

An OpenID Connect client login path exists with PKCE and ID token validation tested against a fake provider, because production identity must be delegated to a real provider rather than invented in the pilot. A GeoVision or project identity provider still has to be selected and validated, because fake provider tests cannot prove interoperability with their tenant.

The portable proof bundle is the lowest friction technical artifact MineAssure owns today, because the verifier is dependency free and runs in Node and in a browser without importing the application. The verifier vectors passed **11 of 11** in this session and the claim self check passed, because the bundle verifier was executed against the repository vectors on 25 December 2026. A JV partner or reviewer can therefore verify a decision bundle without a MineAssure account, because trust enters through a verifier supplied public key set and the bundle states its own limits.

CSV, JSON and hashed export packs already fit finance and auditor workflows without an ERP connector, because the pilot output is evidence for a human finance decision rather than a posting instruction. The absence of an ERP writeback is a feature for the shadow pilot, because no payment system authority is transferred before the register earns trust.

## Semantic boundary that prevents friction

Stack friction is usually semantic before it is technical. The pilot scope should therefore fix five quantities in writing, because each quantity has a different owner and a different evidentiary status.

1. Planned metres or planned work units originate from the exploration programme, because a target or drillhole recommendation expresses intent and does not create a commercial entitlement.
2. Contracted metres or contracted work units originate from the signed and approved contract version, because only approved commercial terms can price a claim.
3. Attested completed units originate from daily field records confirmed by an independent project person, because completed work is the payment evidence quantity.
4. Invoiced units and rates originate from the contractor claim, because a claim is an assertion to be tested and is never adopted as the verified quantity.
5. Approved amounts originate from a distinct finance decision inside authority, because approval converts a determined supported amount into an exportable actual.

MiningClaw references belong at layer one as programme references, and their identifiers should be preserved at layers two to five for traceability, because a drillhole can then be followed from recommendation through contract scope, daily completion, invoice line and approval without copying the geological record into MineAssure. Current pilot records can carry a drillhole or work reference through the existing work reference and source file lineage fields, because a formal external reference entity is not needed to test value on controlled CSV exports.

## Integration tiers in the order they should be earned

Tier 0 is the standalone shadow pilot, because controlled closed period exports test assurance value with zero system access and zero integration cost. Entry needs only a selected project, a contract family, a named attester and a finance owner, because those four items decide whether reconciliation can be determined at all.

Tier 1 is a scheduled record exchange, because repeated CSV or XLSX drops with a checksum manifest remove manual email handling while preserving the human mapping gate. A secure file transfer or object storage drop is sufficient at this tier, because value still comes from reconciliation and attestation rather than from real time synchronization.

Tier 2 is read only API consumption, because MineAssure may need stable programme, contract or daily record references directly from a GeoVision or project system after the pilot proves the data shape. Entry needs a sampled API payload, identifier semantics, pagination and error behaviour, a scoped read only credential and a customer identity provider decision, because building to a guessed interface would create the friction the pilot is meant to avoid.

Tier 3 is outbound evidence delivery, because an accepted assurance pack may belong inside GeoVision project reporting or a JV data room after human approval. Entry needs a receiver specification and a retention rule agreed with the project, because an approved amount should travel with its contract version, evidence references, approval identity and proof hash rather than as a bare total.

Direct database access, shared tenancy, interface embedding and MiningClaw writeback are rejected at every tier for the pilot, because each option couples the assurance record to a system whose internal governance MineAssure has not seen and each option adds security review scope without adding pilot evidence.

## Authentication and data governance fit

The shadow pilot needs no shared login, because synthetic review can use bounded demonstration accounts and real closed period records can be processed under a written data handling arrangement before real user access is granted. Real pilot users should enter through the project or GeoVision identity provider where one exists, because MineAssure already implements an OpenID Connect client path and should not become another password silo for a corporate project.

Hosting jurisdiction, retention period, deletion route, subprocessor list and secondary use prohibition belong in the pilot scope, because exploration data can be commercially sensitive even when invoice evidence appears routine. No project record may be used to train a model under the proposal, because GeoVision model training rights are theirs to grant expressly and MineAssure deterministic rules need no training data to run the pilot.

## Questions for the fit call

1. Which system holds the selected project drill programmes and daily field records today, and can that system export hole identifiers with daily completed metres?
2. Which system holds signed contractor rates and approved variations, and who may confirm the commercial baseline?
3. In what form do contractor invoices arrive today, and does the project finance system accept a reviewed CSV actuals pack as its downstream input?
4. Which identity provider, hosting jurisdiction and retention rule would the project require for real users and records?
5. Who would receive an accepted expenditure evidence pack inside GeoVision or the JV, and in what format would that recipient prefer to verify hashes and approvals?
6. Does any MiningClaw programme reference already flow into contractor instructions, and if so which identifier survives into the daily record and invoice line?

## Recommendation for the external proposal

The proposal should gain a short stack fit section with the standalone first principle, the five quantity definitions and the tier logic in plain language. That wording shows Xuan-Ce that MineAssure will not ask his team to rip out a workflow, grant closed beta access or accept a second master database before value is proven. It also gives him a technical basis to say yes to a decisions call, because the remaining questions are project facts only his side can supply.
