# GitHub patterns for a tenfold better MineAssure

Date 2026-12-11. Owner Nexus Agronomics. Status internal research applied in one implemented slice. Star counts were read from the GitHub API on 2026-12-11. Stars measure attention and adoption. They do not prove that a pattern fits a financial assurance product.

## Verdict

Tenfold better does not mean ten times more features. The useful meaning for MineAssure is ten times more defensible payable decisions per unit of investigator time, with every alert separated from a proven amount. That outcome cannot be claimed from code alone. It needs a measured customer baseline, because the current deployment is a synthetic local pilot and the gap to a paid pilot is production identity, trusted operational sources and private document handling. The value of the popular GitHub patterns below is that they show which small mechanisms raise defensibility fastest. One of those mechanisms was implemented and tested in this change. The rest are ranked next work with explicit rejection reasons where adoption would weaken control.

## The ten most popular GitHub skill collections checked

| Rank | Repository | Stars when checked | Pattern taken from it |
| --- | --- | --- | --- |
| 1 | mattpocock/skills | 344418 | Small composable skills for real engineering rather than process ownership by a framework |
| 2 | obra/superpowers | 335990 | A named development methodology packaged as reusable skills |
| 3 | anthropics/skills | 206755 | Self contained SKILL.md folders with instructions and scripts loaded only when a task needs them |
| 4 | addyosmani/agent-skills | 124005 | A lifecycle from spec to plan to build to test to review to ship where tests are the proof |
| 5 | ComposioHQ/awesome-claude-skills | 81397 | A curated installable catalogue rather than one monolithic skill set |
| 6 | K-Dense-AI/claude-scientific-skills | 60184 | Validated domain skills paired with named databases and evidence sources |
| 7 | hesreallyhim/awesome-claude-code | 59803 | A hand picked directory of skills and tooling for one coding environment |
| 8 | sickn33/agentic-awesome-skills | 51309 | Local catalogue discovery with agent owned selection and plan preview before execution |
| 9 | github/awesome-copilot | 42018 | Community instructions and agents governed in the open |
| 10 | VoltAgent/awesome-agent-skills | 37990 | A curated collection drawn from official developer teams and the community |

The working method adopted from this research is narrow on purpose. Read the catalogue, preview a plan, take only the named patterns that survive contact with the existing ADRs, and reject wholesale installation. That caution matters because a skill folder can carry scripts as well as instructions, so an unreviewed collection is a supply chain decision and not a free upgrade.

## Ten patterns ranked by leverage for MineAssure

| Rank | Pattern and source | Mechanism | Why it matters here | Status |
| --- | --- | --- | --- | --- |
| 1 | Suspected duplicate candidates from ERPNext buying controls and PRD rule R003 | Compare ordered, received, billed and paid quantities in the source system. MineAssure compares contracted, attested and invoiced quantities in the same spirit | Exact reference rejection misses a rekeyed reference and a new invoice number carrying an identical contractor, work code, unit, quantity, rate and service date. Those are presentable duplicates that a spreadsheet review can miss | Adopted in this change as an R003 candidate finding |
| 2 | Candidate not proof from the validation ladder already recorded in ADR-004 | A rule hit starts as a candidate and needs independent validation with a differential proof before it becomes confirmed | A fingerprint match can arise from legitimate split billing on one date. Stating it as a loss would repeat the false precision this codebase already rejected | Adopted in this change through invariant I17 |
| 3 | Generated client from OpenAPI from fastapi/full-stack-fastapi-template at 46456 stars | The frontend client is generated from the API schema so request and response shapes cannot drift silently | The web client currently routes through a permissive any typed helper. A generated contract turns schema drift into a build failure instead of a runtime surprise | Next slice and already approved in ADR-003 |
| 4 | Property based testing from HypothesisWorks/hypothesis at 9452 stars | Generated inputs are searched and failing cases are shrunk to a simple counterexample | Money conservation and fingerprint matching have large input spaces that hand picked examples under sample. Shrunk cases become permanent regression tests | Partly present through generated allocation tests and new fingerprint cases. Full generated input search is next |
| 5 | Structured document conversion from docling-project/docling at 71810 stars and microsoft/markitdown at 200802 stars | Documents become structured data with layout and table information retained instead of flat text | Contractor invoices and contracts arrive as documents in a real pilot. Flat text loses the row structure that quantity and rate assurance depends on | Next after quarantine and scanning exist. Adopting conversion before scanning would weaken the file ingestion gate |
| 6 | Typed document elements from Unstructured-IO/unstructured at 15845 stars | A document is partitioned into typed elements such as tables and narrative text before downstream processing | Tables need cell level validation while narrative needs retention for disputes. One undifferentiated text blob forces one weak validation path | Next together with pattern 5 |
| 7 | Production template discipline from fastapi/full-stack-fastapi-template and the addyosmani lifecycle | Authentication, tests, continuous integration and deployment are treated as one shipped system | MineAssure already has much of this locally. The remaining pilot risk is production identity, monitoring and recovery rather than another local feature | Already partly present. Production identity and recovery remain the top external gate |
| 8 | Small composable skills from mattpocock/skills and anthropics/skills | One recipe per task keeps each change reviewable and removable | This repository already records decisions in ADRs and rejected the scalar confidence score in ADR-004. Small adopted patterns with named rejections preserve that discipline | Adopted as the working method for this change |
| 9 | Catalogue discovery and plan preview from sickn33/agentic-awesome-skills | Skills are discovered and selected deliberately before anything runs | Popularity is not review. Previewing the slice before execution records what was taken and what was refused | Adopted for research selection. Wholesale collection installation is rejected |
| 10 | Rendered UI verification from vercel-labs/agent-browser at 56054 stars and Playwright practice in the FastAPI template | The running interface is exercised in a browser instead of being inferred from source | A duplicate candidate is only useful if an investigator can see and act on it. Existing Playwright journeys prove finance flows in a browser | Already present through five browser journeys. Extending coverage to the new finding is next |

## What was implemented

A suspected duplicate signal now runs inside persisted reconciliation. The engine compares a contractor scoped fingerprint made from work code, unit, quantity, unit price and service date, and it also compares the normalised supplier reference so that INV-0012 and inv 0012 are recognised as the same reference under a different invoice. The match returns the prior invoice identity and the basis. The finding uses rule R003 with high severity and the word candidate in its message. It carries no quantified amount and it changes no supported, unverified or variance amount, because PRD rule R003 says flag the candidate and do not auto reject. The persisted run stores the prior invoice identity and basis in its snapshot and the rule set version moved from pilot-1.1 to pilot-1.2 so new findings are distinguishable in provenance. Assurance core invariant I17 now fails any suspected duplicate candidate that carries a quantified amount or lacks remediation. The development preview endpoint accepts the same candidate object so the preview path and the persisted path cannot diverge.

## What already exists and must not be rebuilt

Row level tenant isolation, allocation locking, immutable approvals, separation of duties, durable reconciliation jobs, reversal and dispute workflows, signed exports and backup rehearsal already exist in the local pilot. Rebuilding any of them under a new framework would spend the pilot budget on churn. The Rust spike and the rejection of tRPC in ADR-003 also stand, because the measured bottleneck is persistence and not the pure engine, and because a second language only earns its place through a conformance certified distribution need.

## Rejected patterns

1. Replacing MineAssure with a generic ERP such as ERPNext was rejected because a general ledger and inventory suite does not own the payable proof problem for attested mining contractor work. The useful mechanism was three way comparison. The surrounding product was not.
2. A scalar duplicate score was rejected because an average hides whether the reference, the amount or the date matched. The finding now states one basis and the prior invoice identity.
3. Automatic rejection on a fingerprint match was rejected because legitimate split billing can share a date and a rate. The case workflow exists precisely so a person investigates with evidence.
4. Document conversion before malware scanning and quarantine was rejected because extraction tools parse hostile input. Parsing must follow the file safety gate and not precede it.
5. Installing a popular skill collection wholesale was rejected because a skill can include scripts. Selection must stay item by item with a recorded reason.

## How tenfold gets proven

1. Run the new candidate detection in shadow mode on a redacted customer invoice batch and record candidate count, confirmed duplicate count and false positive count after AP investigation.
2. Measure investigator minutes per exception before and after, because the claim is about defensible decisions per hour and not about alerts created.
3. Measure close days and dispute days on the pilot contractor spend against the baseline agreed before deployment.
4. Publish the measured result including a zero or negative result, which is the validation discipline already written in the research documents.

Until that measurement exists, the correct claim is narrower. A named residual gate in the requirements matrix, customer fuzzy duplicate policy and false positive assessment under FR-04, now has a deterministic candidate mechanism with tests and an invariant. The policy decision about tolerances and write off thresholds still belongs to the customer.

## Recheck 2026-12-13, same ten, fresh star counts

The ten collections were re-read from the GitHub API on 2026-12-13 for the RFC standards slice. The ranking is unchanged and every count moved up by a few hundred to a few thousand, which is consistent with attention, not with quality. Stars are still not review.

| Rank | Repository | Stars 2026-12-13 | Stars 2026-12-11 |
| --- | --- | --- | --- |
| 1 | mattpocock/skills | 346247 | 344418 |
| 2 | obra/superpowers | 337250 | 335990 |
| 3 | anthropics/skills | 207716 | 206755 |
| 4 | addyosmani/agent-skills | 124544 | 124005 |
| 5 | ComposioHQ/awesome-claude-skills | 81582 | 81397 |
| 6 | K-Dense-AI/claude-scientific-skills | 60457 | 60184 |
| 7 | hesreallyhim/awesome-claude-code | 59968 | 59803 |
| 8 | sickn33/agentic-awesome-skills | 51452 | 51309 |
| 9 | github/awesome-copilot | 42093 | 42018 |
| 10 | VoltAgent/awesome-agent-skills | 38062 | 37990 |

### What was taken into the RFC standards slice

1. **Small composable units** from mattpocock/skills and anthropics/skills. Four independent modules (jcs, merkle, jws, ids) instead of one standards utility, each with its own focused test file, so one can be reviewed or removed without the others.
2. **Tests as the proof** from addyosmani/agent-skills. The RFC number table came from the RFC itself, and every Merkle proof is verified exhaustively for small trees rather than by one example.
3. **Validated domain knowledge paired with named sources** from K-Dense-AI/claude-scientific-skills. Each adopted standard cites the RFC section and the subject-index page it came from. Nothing is claimed from memory.
4. **Plan preview before execution** from sickn33/agentic-awesome-skills. The triage rule and the rejected list were written before code, and they are recorded in docs/research/rfc-subject-fit-map.md and ADR-006.
5. **Item by item selection** from the earlier working method. No collection was installed, and no standard was adopted because it was popular. Each one needed a trust boundary or an external verifier.
