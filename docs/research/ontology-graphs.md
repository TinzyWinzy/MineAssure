# Ontology graphs for mining contractor cost assurance

Date 2026-12-07. Owner Nexus Agronomics. Status internal. These graphs define the domain that MineAssure reasons about. The implemented entity model is the source for Graph 1. Graph 2 is the sector problem space assembled from the evidence review. Graph 3 connects them so a build decision can be traced to a problem and a proof.

## Design rules

1. Separate what is declared, what is observed, what is computed and what is decided. A claim is never promoted to a fact by the system.
2. Reify every relationship that carries money, quantity or authority. An allocation is a node, an approval is a node, not an attribute.
3. Every node has provenance. Every amount has a path to a contract term, a work record, an invoice line and a human decision.
4. Absence is not zero. Missing evidence yields unverified, never a silent default.
5. The graph is the product contract. If a required path is missing, the amount cannot be approved.

## Graph 1, the assurance proof graph

The graph of MineAssure as implemented. It answers one question for every payable amount, what is the full chain of custody from contract entitlement to attested work to invoice claim to human decision.

```mermaid
flowchart TB
  subgraph T["Tenancy and identity"]
    ORG[Organisation]
    SITE[Site]
    USER[User]
    MEM[Membership]
    ROLE[Role and scope]
  end
  subgraph K["Contract truth"]
    CTR[Contractor]
    CON[Contract]
    VER[ContractVersion]
    RATE[RateLine]
    VAR[ContractVariation]
  end
  subgraph E["Operational evidence"]
    EF[EvidenceFile]
    WR[WorkRecord]
    ATT[Attestation]
    ALLOC[EvidenceAllocation]
  end
  subgraph C["Invoice claim"]
    INV[Invoice]
    IL[InvoiceLine]
  end
  subgraph A["Assurance"]
    RUN[ReconciliationRun]
    RES[LineResult]
    FIND[Finding]
  end
  subgraph D["Decision and output"]
    CASE[Case]
    DEC[Approval]
    EXP[ExportBatch]
    EXL[ExportLine]
  end
  AUD[AuditEvent]
  ORG --> SITE
  ORG --> MEM
  USER --> MEM
  MEM --> ROLE
  SITE --> CON
  CTR --> CON
  CON --> VER
  VER --> RATE
  VER --> VAR
  EF --> WR
  WR --> ATT
  WR --> ALLOC
  INV --> IL
  IL --> ALLOC
  RATE --> RUN
  ALLOC --> RUN
  IL --> RUN
  RUN --> RES
  RES --> FIND
  FIND --> CASE
  CASE --> DEC
  DEC --> EXP
  EXP --> EXL
  AUD -.-> RUN
  AUD -.-> DEC
  AUD -.-> EXP
```

### Node classes

| Node | Layer | Meaning | Key properties | Epistemic status |
| --- | --- | --- | --- | --- |
| Organisation | Tenancy | Customer legal entity | id, name | Declared |
| Site | Tenancy | Mine, quarry or plant | id, org, timezone | Declared |
| User | Identity | Person | id, public key | Credential verified |
| Membership | Identity | Role grant | user, org, site, role | Declared and audited |
| Contractor | Party | Supplier | id, legal name, tax id | Declared |
| Contract | Agreement | Commercial relationship | id, site, contractor, currency, pricing model | Declared |
| ContractVersion | Agreement | Approved effective terms | effective from and to, status, hash | Approved fact |
| RateLine | Agreement | Price per work code and unit | work code, unit, rate, effective interval, cap | Approved fact |
| ContractVariation | Agreement | Approved change | scope, effective dates, approval | Approved fact |
| EvidenceFile | Provenance | Source document | checksum, MIME, uploader, retention | Observed |
| WorkRecord | Evidence | Delivered quantity | work code, contractor, date, shift, quantity, unit | Attested observation |
| Attestation | Evidence | Independent confirmation | attester, method, timestamp | Attested |
| EvidenceAllocation | Evidence | Quantity reserved against a line | work record, invoice line, quantity, consumed | Computed and locked |
| ImportBatch | Provenance | Validated ingestion | mapping version, idempotency key, rejects | Observed |
| Invoice | Claim | Contractor assertion | supplier number, period, currency, total, fingerprint | Claimed |
| InvoiceLine | Claim | Priced work assertion | work code, quantity, rate, amount, service period | Claimed |
| ReconciliationRun | Computation | Frozen evaluation | input hash, rule set version, status | Reproducible |
| LineResult | Computation | Outcome per line | invoiced, supported, unverified, variance | Computed |
| Finding | Computation | Rule classification | rule code, severity, amounts | Computed |
| Case | Process | Investigation | state, owner | Human process |
| CaseComment | Process | Reasoning record | author, body, timestamp | Human statement |
| Approval | Decision | Authority exercised | actor, role, amount, limit, timestamp, signature | Decided |
| ExportBatch | Output | Approved snapshot | hash, signature, period | Frozen |
| ExportLine | Output | One approved amount | line, amount, currency | Frozen |
| AuditEvent | Control | Append only trail | actor, action, object, before, after, correlation | Recorded |
| JobRun | Operations | Async execution | kind, status, retries | Recorded |
| UserPublicKey | Identity | Signature verification | user, key, validity | Declared |

### Edge classes

| Edge | From | To | Cardinality | Authority |
| --- | --- | --- | --- | --- |
| owns | Organisation | Site | 1 to many | Tenancy boundary |
| grants | Organisation | Membership | 1 to many | Role assignment |
| holds | User | Membership | 1 to many | Identity to role |
| is party to | Contractor | Contract | 1 to many | Supplier relationship |
| governs | Contract | ContractVersion | 1 to many | Terms over time |
| prices | ContractVersion | RateLine | 1 to many | Entitlement |
| amends | ContractVariation | ContractVersion | many to 1 | Approved change |
| contains | EvidenceFile | WorkRecord | 1 to many | Provenance |
| attests | WorkRecord | Attestation | 1 to 1 or more | Independent confirmation |
| reserves | EvidenceAllocation | WorkRecord and InvoiceLine | Reified many to many | Quantity consumption |
| claims | Invoice | InvoiceLine | 1 to many | Contractor assertion |
| evaluates | ReconciliationRun | InvoiceLine | 1 to many | Frozen computation |
| applies | ReconciliationRun | ContractVersion | many to 1 | Effective terms used |
| produces | ReconciliationRun | LineResult | 1 to many | Outcome |
| raises | LineResult | Finding | 1 to many | Rule classification |
| investigates | Case | Finding | Many to many | Human process |
| decides | Approval | Case | Many to 1 | Authority |
| freezes | ExportBatch | Approval | Many to many | Output snapshot |
| records | AuditEvent | Any node | Many to many | Control |

### Amount state graph

```mermaid
flowchart LR
  INVAMT[Invoiced] -->|rate and evidence match| SUP[Provisionally supported]
  INVAMT -->|missing or conflicting evidence| UNV[Unverified]
  UNV -->|new evidence and new run| SUP
  SUP -->|human decision within authority| APR[Approved]
  APR --> EXPAMT[Exported]
  INVAMT -.->|single payable comparator| QV[Quantified variance]
  APR -.->|agreed correction| ADJ[Confirmed adjustment]
  ADJ -.->|evidenced receipt| REC[Recovered cash]
```

The variance is one comparison between invoiced and supported. Rule findings never sum into an exposure number. Unverified is not overcharge. A zero approved amount is a valid outcome, not a failed detection.

### Invariants

| ID | Invariant | Consequence if violated |
| --- | --- | --- |
| I1 | For any invoice line and service date, exactly one approved rate applies. | Ambiguous entitlement, payment cannot be defended. |
| I2 | Allocations against a work record never exceed its attested quantity. | Same work pays twice. |
| I3 | A work record quantity cannot support two lines beyond its attested quantity. | Duplicate claim passes review. |
| I4 | Provisionally supported amount never exceeds the invoiced amount or eligible quantity times approved rate. | Support is inflated. |
| I5 | Approved amount never exceeds provisionally supported amount or the actor delegation limit. | Overpayment by authority error. |
| I6 | Approver is distinct from preparer and attester for the same line. | Self approval, fraud or error. |
| I7 | An approval is valid only for the run snapshot it references. | Stale decision approved after new evidence. |
| I8 | Export lines reproduce the approved snapshot, not a live recalculation. | Paid amount differs from decided amount. |
| I9 | Every state transition emits an audit event with actor, before, after and reason. | No defensible history. |
| I10 | Findings are classifications, never accusations of fraud. | Legal and relationship harm. |

## Graph 2, the sector problem ontology

The problem space that mining operators, contractors and finance teams actually experience. It is assembled from the evidence review, so each problem carries a source ID and a grade.

```mermaid
flowchart TB
  subgraph L["Leakage mechanisms"]
    P1[Rate drift]
    P2[Quantity overstatement]
    P3[Duplicate claim]
    P4[Phantom work]
    P5[Unauthorised variation]
    P6[Standby abuse]
  end
  subgraph I["Information failures"]
    P7[Missing evidence]
    P8[Conflicting evidence]
    P9[Siloed systems]
    P10[Work code mismatch]
  end
  subgraph F["Process failures"]
    P11[Manual reconciliation]
    P12[Slow close]
    P13[Dispute latency]
    P14[Approval control gaps]
    P15[Weak audit trail]
  end
  subgraph O["Consequences"]
    Q1[Cash leakage]
    Q2[Working capital lockup]
    Q3[Dispute and arbitration cost]
    Q4[Audit finding]
    Q5[Production interruption]
    Q6[Relationship damage]
  end
  P1 --> Q1
  P2 --> Q1
  P3 --> Q1
  P4 --> Q1
  P5 --> Q1
  P6 --> Q1
  P7 --> Q2
  P8 --> Q3
  P9 --> P11
  P9 --> P12
  P10 --> P11
  P11 --> Q1
  P11 --> Q2
  P13 --> Q3
  P13 --> Q6
  P14 --> Q1
  P14 --> Q4
  P15 --> Q3
  P15 --> Q4
  Q2 --> Q5
  Q3 --> Q6
```

### Problem classes

Willingness to pay is a hypothesis, not a measurement. Strong means money is directly at stake or a control is mandatory. Unknown means customer discovery must decide.

| ID | Problem | Mechanism | Evidence | Who feels it | Willingness to pay | MineAssure fit |
| --- | --- | --- | --- | --- | --- | --- |
| P1 | Rate drift | Multiple contract versions, backdated variations, wrong rate applied to a service date. | S9, S10 | Mine finance and contract admin | Strong | Strong |
| P2 | Quantity overstatement | Invoiced hours, tonnes or metres exceed attested work. | S8, S9 | Mine operations and finance | Strong | Strong |
| P3 | Duplicate claim | Same invoice, ticket or work claimed more than once, across periods or suppliers. | S12 | Mine finance | Strong | Strong |
| P4 | Phantom work | Work claimed with no operational trace. | S9 | Mine operations | Medium | Partial, needs a trusted evidence feed |
| P5 | Unauthorised variation | Change applied without approval or outside its effective dates. | S10 | Mine contract admin | Strong | Strong |
| P6 | Standby abuse | Standby hours billed without a contracted reason or with the wrong rate. | S9 | Mine and contractor | Medium | Partial |
| P7 | Missing evidence | Shift logs, tickets or attestations absent at review time. | S4, S7 | Mine finance | Medium | Strong |
| P8 | Conflicting evidence | Two sources disagree on quantity or identity. | S4 | Mine operations | Medium | Strong |
| P9 | Siloed systems | Contract, operations, telemetry and ERP do not exchange data. | S3, S4 | Mine and contractor | Unknown | Partial, integration dependent |
| P10 | Work code mismatch | Contractor code, mine code and contract code differ. | S9 | Both | Medium | Partial |
| P11 | Manual reconciliation | Spreadsheets, email and re-keying carry the control. | S13 | Mine finance | Strong | Strong |
| P12 | Slow close | Reconciliation delays month end and payment cycles. | S13 | Mine finance and contractor | Medium | Partial |
| P13 | Dispute latency | Disagreement unresolved without a shared evidence record. | S10, S11 | Both | Strong | Strong |
| P14 | Approval control gaps | Self approval, unclear delegation, no separation of duties. | S12 | Mine finance and audit | Strong | Strong |
| P15 | Weak audit trail | No reproducible record of what was decided and why. | S11, S12 | Mine, auditor, partner | Strong | Strong |

### Consequence classes

| ID | Consequence | What it costs | Observable signal |
| --- | --- | --- | --- |
| Q1 | Cash leakage | Paid amount above entitlement | Variance between invoiced and supported, duplicate recovery |
| Q2 | Working capital lockup | Valid work unpaid while evidence is missing | Aged unverified items, days to pay |
| Q3 | Dispute and arbitration cost | Legal spend, management time, withheld payment | Open disputes, arbitration exposure |
| Q4 | Audit finding | Remediation, controls opinion, partner confidence | Failed control tests, missing evidence |
| Q5 | Production interruption | Contractor stops work over payment | Contractor payment hold events |
| Q6 | Relationship damage | Contractor churn, pricing premium | Renewal and escalation terms |

## Graph 3, problem to capability map

Capabilities are the build units. Status is what the repository actually implements today, not what the PRD aspires to.

| ID | Capability | Problems served | Status today | Why it matters |
| --- | --- | --- | --- | --- |
| C1 | Tenant, site, role and membership | P14, P15 | Built | Isolation and authority are prerequisites for client data. |
| C2 | Contract register and effective versions | P1, P5 | Built | Entitlement must be frozen as of the service date. |
| C3 | Rate lines, caps and variations | P1, P5, P6 | Built, single pricing model | Rate truth is the core comparison. |
| C4 | Evidence register and independent attestation | P4, P7, P8 | Built | Proof of work before proof of payment. |
| C5 | Evidence allocation with consumption | P2, P3 | Built | Prevents the same work paying twice. |
| C6 | Deterministic rules R001 to R008 | P1, P2, P3, P5, P7 | Built | Explainable, reproducible classification. |
| C7 | Reconciliation snapshots and line results | P15 | Built | Reproducibility is the audit claim. |
| C8 | Case, comments and exception lifecycle | P13, P15 | Built | Disputes need a shared record. |
| C9 | Approval, delegation and separation of duties | P14, P15 | Built | Human authority is the control. |
| C10 | Audit events | P15 | Built | Every decision traceable. |
| C11 | Export batches and signed outputs | P15 | Built | The paid number equals the decided number. |
| C12 | CSV and XLSX ingestion with mapping | P7, P11 | Built | Entry path for paper and ERP extracts. |
| C13 | AVA or telemetry API ingestion | P2, P4, P9 | Missing | Data access is the gating dependency. |
| C14 | ERP and AP invoice intake | P3, P11 | Missing | Re-keying is friction and error. |
| C15 | Multi pricing models, tonne, metres, standby, minimums | P2, P6 | Missing | One hourly model limits the market. |
| C16 | Dispute evidence pack | P13, P15 | Partial | The audit ready bundle is the differentiator in a dispute. |
| C17 | Contract document extraction with human confirmation | P1, P5 | Missing | Onboarding cost falls, AI stays assistive. |
| C18 | Contractor portal | P8, P13 | Missing | Shared evidence reduces disputes. |
| C19 | Benchmark analytics | P1, P6 | Missing | Needs data scale, later. |
| C20 | Enterprise identity, SSO and MFA | P14 | Partial, application scoped | Procurement gate for real mines. |

## How the graphs connect

A build decision is justified when it serves a problem with evidence, moves a capability from missing to built, and strengthens at least one invariant. For example, AVA ingestion serves P2 and P4, implements C13, and strengthens I2 and I3 because allocation can be computed from more reliable work records. A capability that serves no problem or weakens an invariant is not built.

The problem graph also sets the sales narrative. P1, P2, P3, P11, P14 and P15 are the problems where the money and the control are direct. P9 and P12 are integration and convenience. P13 and P15 are where the audit ready record becomes defensible in a dispute. The build recommendation ranks these.
