# Technical disclosure, evidence allocated assurance method

Confidential. Prepared 2026-12-07 for Nexus Agronomics and its counsel.

Author and inventor contact, Tinotenda Brandon Duma, Nexus Agronomics.

Status. Technical record of a reduction to practice. It is not a legal opinion, a patentability opinion or a freedom to operate analysis. No prior art search has been performed. Counsel must evaluate eligibility, novelty and claim scope in each jurisdiction.

## 1. Field

Computer implemented methods for assuring amounts payable under mining and heavy industry service contracts, where a payment claim is evaluated against effective contractual terms and independently attested operational evidence before a human decision.

## 2. Problem

A contractor invoice asserts a quantity and a rate for a service period. The mine holds a contract with versions, variations, caps and effective dates. Operations holds shift logs, telemetry, weighbridge tickets and dispatch records. Finance must decide what to pay from these fragments, commonly in spreadsheets.

Existing systems address parts of the problem and leave a gap.

- ERP matching compares a purchase order, a receipt and an invoice. It does not model attested work quantities, rate cards effective on a service date, or the allocation of one work record across claims.
- Fleet and dispatch systems produce operational truth. They do not adjudicate a payable amount or produce an approval record.
- Accounts payable automation detects duplicate invoices. It does not know a work code, an equipment hour or a shift attestation.
- Contract management stores the agreement. It does not connect a clause to an invoice line and a decision.

The consequence is an amount that cannot be reproduced, a dispute that becomes archaeology, and an approval trail that does not prove who decided what, on which evidence, under which authority.

## 3. Summary of the method

A graph of typed facts is assembled for one tenancy and site. Contract truth defines entitlement over time. Attested work defines observed quantity with provenance. An invoice defines a claim. Allocations bind claims to observations under a conservation constraint. A frozen run computes a supported amount, an unverified amount and a single variance comparator. A case records investigation. A distinct human approver exercises a scoped delegation. An immutable, signed export freezes the approved amounts. Every transition is an audit event.

A set of invariants is checked over the graph. An amount may leave the system only if a complete, current and authorized path exists from an approved contract term, through attested evidence and an invoice claim, to a human decision.

## 4. Detailed description

### 4.1 Typed ontology

Nodes are immutable records with stable identity. The core node classes are organisation, site, user, membership, contractor, contract, contract version, rate line, contract variation, evidence source, evidence file, work record, evidence allocation, invoice, invoice line, reconciliation run, line result, finding, delegation, approval, export batch, export line, audit event and dispute.

Each node carries only the facts of its class. Mutable business facts carry a valid interval and a recorded timestamp, which separates business time from transaction time.

### 4.2 Contract truth

A contract has one or more approved versions. A version has an effective interval, a content hash and an approver. A rate line belongs to a version and has a work code, a unit, an exact rate, an effective interval and an optional cap. A variation is an approved change with its own effective interval.

For a given invoice line and service period, exactly one approved contract version must cover the entire service period, and exactly one rate line must match the work code and unit over that period. Zero matches is a missing entitlement. Two matches is an ambiguity. Either is a blocking finding, never a default rate.

### 4.3 Evidence and attestation

An evidence file has a source, a checksum and an uploader. A work record has a work code, a quantity with unit, a service date and shift, and an attester distinct from the uploader. A record that is not attested cannot support a payment.

### 4.4 Allocation and conservation

An evidence allocation is a reified edge between a work record and an invoice line, carrying a quantity. The sum of allocations against one work record never exceeds its attested quantity. One work record and one invoice line pair appears at most once. The allocation unit matches both sides. This makes double payment structurally impossible rather than a warning to be reviewed.

### 4.5 Deterministic evaluation

A reconciliation run freezes the input snapshot hash and the rule set version. A line result records the invoiced amount, the supported amount, the unverified amount and a single variance equal to invoiced minus supported. Rule findings never sum into an exposure number. Missing evidence produces unverified, not zero and not an overcharge.

### 4.6 Amount states

Invoiced is a claim. Provisionally supported is a refined claim linked to attested evidence and an approved effective rate. Unverified is an amount whose support cannot be determined. Quantified variance is one comparator. Approved is an explicit decision by an authorized actor. Confirmed adjustment is a separately agreed correction. Recovered cash is separately evidenced.

### 4.7 Authority and decision

A delegation grants a user a role, a site, a monetary limit and a validity interval. An approval references the line result, the run, the delegation and the amount. The approver is distinct from the invoice preparer, the work attester, the contract approver and the delegation grantor. The approved amount cannot exceed the supported amount or the delegation limit.

### 4.8 Staleness and immutability

An approval is bound to the run snapshot it references. If a newer completed run exists before the decision, the approval is a violation. An export line reproduces the approved amount, and a divergence, a superseded approval or a duplicate approval in a batch is a violation. The export carries a content hash and a signature.

### 4.9 Executable invariant set

Sixteen invariants are checked over the graph, I1 to I16 as recorded in `packages/mineassure-assurance/src/mineassure_assurance/invariants.py`. They cover rate uniqueness, evidence conservation, duplicate claims, support bounds, approval bounds, separation of duties, staleness, export immutability, audit completeness, non accusatory findings, non negative amounts, currency consistency, future facts, reversal bounds, finding validation and remediation. Verification is deterministic and ordered.

### 4.10 Validation ladder

A rule hit is a candidate, not a proof. A finding validation record carries a status from candidate through requires evidence, validated, confirmed or likely false positive, the validator identity, a rationale, and for validated or confirmed statuses a differential proof consisting of the baseline amount, the contested amount and their difference. Confirmation requires an earlier validation record and a signature, and the validator cannot be the creator of the run. High severity findings must carry a remediation. This separates a machine classification from an independently validated exception.

## 5. The technical contribution of the combination

The individual rules are conventional. The contribution is the combination and the constraints, stated precisely.

1. Entitlement is resolved by covering the entire service period with exactly one approved version and one rate line, and ambiguity is blocking.
2. Attested evidence is allocated as a conserved resource across claims, so one work record cannot pay twice.
3. Support is bounded simultaneously by the claim, the allocated evidence and the effective rate.
4. Approval is bounded by support and by a scoped delegation, and independence is enforced against four distinct roles.
5. A decision is valid only against the frozen run it references, and an export must reproduce that decision exactly.
6. The whole model is verifiable as a set of invariants over a portable graph, which makes conformance testable by a third party.

Counsel should assess whether this combination constitutes patent eligible subject matter. It may be characterized as a technical improvement in the integrity and verifiability of a payment process rather than an abstract financial rule.

## 6. Embodiments and licensing modes

- SDK license. The assurance core is embedded in a mining ERP, a fleet platform such as AVA, or an AP automation product. The core is dependency free and portable.
- Assurance as a service. The operator runs the product for a mine and exports approved costs.
- White label. An audit or advisory firm runs the method under its own brand.
- Conformance and certification. The ontology and invariant suite are published as an open specification, and a certification mark is licensed to implementations that pass the conformance tests. This is the strongest long term position because it makes the specification the standard while the certification and reference implementation remain controlled.
- Data and benchmark license. Aggregated, anonymized rate and exception benchmarks, only with consent and sufficient scale.

## 7. Prior art categories to search

- ERP three way matching and invoice approval workflows.
- Accounts payable automation and duplicate payment detection.
- Mining fleet management, dispatch and telemetry.
- Contract lifecycle management.
- Construction and mining claims audit.
- Production sharing contract cost recovery audit.
- Evidence management and chain of custody systems.
- Delegation of authority and segregation of duties controls.

The distinguishing search terms are attested work allocation, effective dated rate line, conservation constraint, payable assurance graph, immutable approval snapshot and conformance invariant.

## 8. Draft claim concepts for counsel

These are technical statements, not legal claims.

1. A computer implemented method comprising, receiving an approved effective dated contract version having a rate line, receiving a work record having an attested quantity and a provenance reference, receiving an invoice line having a claimed quantity and a service period, allocating a portion of the attested quantity to the invoice line under a conservation constraint, freezing an input snapshot, computing a supported amount bounded by the claimed amount, the allocated quantity priced at the rate effective over the service period, classifying a remainder as one of unverified and a single quantified variance, requiring an approval by an actor distinct from the preparer and the attester within a scoped delegation, and emitting an immutable signed export that reproduces the approved amount.
2. The method of concept 1, wherein resolving the effective rate requires exactly one approved contract version covering the entire service period and exactly one rate line matching the work code and unit, and wherein zero or multiple matches produce a blocking finding.
3. The method of concept 1, wherein the allocation is a reified graph edge carrying quantity, and the sum of allocations against the work record never exceeds the attested quantity.
4. The method of concept 1, wherein the approval references the frozen run and a newer completed run before the decision is a blocking violation.
5. The method of concept 1, wherein the export line is compared to the approval amount, the approval supersession state and the invoice line identity, and any divergence is a blocking violation.
6. The method of concept 1, wherein the actor independence is checked against the invoice preparer, the work attester, the contract version approver and the delegation grantor.
7. The method of concept 1, wherein a set of invariants is evaluated over a portable graph and the ordered result is deterministic for a frozen snapshot.
8. A system comprising a typed append only graph container, an index builder and an invariant engine configured to perform the method of concept 1.
9. A non transitory computer readable medium storing instructions that perform the method of concept 1.

## 9. Trade secret inventory

- The exact invariant formulations and their severity policy.
- The allocation and conservation algorithm, including consumption and unit checks.
- The amount state machine and financial semantics.
- The mutation test corpus that proves each invariant detects its targeted failure.
- The graph snapshot codec and machine readable ontology generation.
- Future customer mapping tables, work code normalization and benchmark data.

Trade secret protection requires access control, confidentiality agreements, need to know access and records of disclosure. The repository is private. Any publication of the ontology must be deliberate.

## 10. Reduction to practice

| Artifact | Location |
| --- | --- |
| Executable core | `packages/mineassure-assurance/src/mineassure_assurance/` |
| Entity ontology, 27 node classes | `packages/mineassure-assurance/src/mineassure_assurance/entities.py` |
| Invariant engine, I1 to I16 | `packages/mineassure-assurance/src/mineassure_assurance/invariants.py` |
| Deterministic verifier | `packages/mineassure-assurance/src/mineassure_assurance/verify.py` |
| Portable snapshot codec | `packages/mineassure-assurance/src/mineassure_assurance/snapshot.py` |
| Machine readable ontology | `docs/assurance/ontology.json` |
| Conformance tests, 35 passing | `packages/mineassure-assurance/tests/test_ontology.py` |

The test suite includes one baseline graph that satisfies every invariant, one targeted mutation per invariant, a generated conservation property over 100 cases, a snapshot round trip and a CLI contract test.

## 11. Legal questions for counsel

1. Is the method patent eligible in the target jurisdictions, and does it have a technical effect beyond a financial arrangement.
2. Is a provisional application advisable before the next customer disclosure, and what is the priority date strategy.
3. Should the ontology be published as an open standard to build adoption, or held as a trade secret.
4. What confidentiality agreements are needed before sharing the specification with AVA, Starseed, mines or auditors.
5. What trademark protection is available for the name and the certification mark.
6. What data protection and consent terms are needed for any benchmark dataset.
7. Which jurisdiction governs licenses, given the Zimbabwe and Mauritius footprint.

## 12. Recommended sequence

1. File a provisional application on the method and system concepts if counsel finds eligibility, with this disclosure as the technical record.
2. Register the name and any certification mark.
3. Keep the invariant engine, test corpus and financial semantics as trade secrets under written confidentiality controls.
4. Publish only the ontology summary under a controlled license after the priority date.
5. Validate with one paying pilot before spending on international filings.
