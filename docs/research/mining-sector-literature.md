# Mining contractor cost assurance, literature and evidence review

Date 2026-12-07. Owner Nexus Agronomics. Status internal research. These sources inform the MineAssure problem map. They are not customer commitments or measured pilot results.

## Method

Web searches were run on 7 December 2026 across mining cost overruns, contractor management, Mining 4.0 interoperability, accounts payable controls, drilling and haulage billing, mining arbitration and the Zimbabwean payment context. Retrieved pages and search summaries were read. Not every primary document was opened in full, so each claim carries a source ID and an evidence grade.

## Evidence grades

| Grade | Meaning |
| --- | --- |
| A | Primary document or peer reviewed source read directly. |
| B | Named industry research or primary practitioner source. |
| C | Vendor claim or secondary citation. Directionally useful, not verified. |
| D | Our inference from other evidence. |

## Source register

| ID | Source | Type | Grade | Claim used |
| --- | --- | --- | --- | --- |
| S1 | McKinsey, Getting big mining projects right, 2017 | Industry research | B | More than four out of five mining projects come in late and over budget, by an average of 43 percent. |
| S2 | McKinsey, The capex crystal ball | Industry research | B | 83 percent of recent major mining and metals projects faced cost and schedule trouble, capex overruns above 40 percent, schedule delays of 20 to 30 percent, megaprojects at 79 percent cost overrun and 52 percent delay on average. |
| S3 | EY, Risks and opportunities for mining and metals in 2026 | Industry research | B | Production variability, siloed operating models, weak integration between operations and maintenance, digital transformation yet to deliver real productivity gains, high energy and labour costs, and tariffs and royalties pushing up logistics and procurement costs. |
| S4 | Mining Magazine, Getting mining i4.0 wheels in motion | Practitioner publication | B | Mining systems were not designed to exchange information in a standard way. Data silos and lossy handovers persist between departments and vendors. |
| S5 | Banda and Chanda 2020, cited in a 2026 Kanshanshi mine study | Secondary citation | C | 70 percent of mining projects in Zambia experience budget overruns. Cited second hand, the original was not read. |
| S6 | Journal of Economics, Business and Commerce, risk management and cost management in Kitwe mining companies, 2026 | Journal abstract | C | 84.3 percent of respondents reported reduced cost overruns where risk management was applied, while the measured association with cost was weak. Small sample, self reported. |
| S7 | Management Controls, State of Contractor Management in Mining, survey of 140 mining companies | Vendor survey | C | 84 percent of respondents were satisfied with their contractor management system while 60 percent reported projects behind schedule or over cost. Top challenges were skill mix, manpower visibility and budget. |
| S8 | K-MINE, fleet monitoring product page | Vendor claim | C | Mining operations commonly report 5 to 12 percent overreporting on contractor haulage. The vendor sells the fix, so the number is not independent. |
| S9 | DrillLogs, drilling invoice and rate card guides | Practitioner guidance | C | Drilling invoices are checked line by line against shift records and the rate card in force on the work date. Standby reasons, depth bands and mobilisation lines are common dispute sources. |
| S10 | Contract mining agreement filed with the SEC | Primary contract | A | Monthly reconciliation of work value against advance payments, with tonnage from the mine system, plus an arbitration clause. |
| S11 | Discovery Alert, mining arbitration guide, 2026 | Vendor summary | C | Mining disputes frequently exceed USD 100 million, and arbitration costs are typically 2 to 4 percent of the disputed amount. |
| S12 | MineralTree and Invoice Data Extraction, accounts payable controls | Practitioner guidance | C | Duplicate invoice detection, vendor master verification, segregation of duties, matching and audit trails are the standard AP controls. |
| S13 | Truewind and Cloudmaven, month end close | Vendor guidance citing a Ledge study | C | 94 percent of finance teams use Excel in month end close, and teams spend 60 to 70 percent of close time on data collection and formatting. |
| S14 | Equity Axis and Newsday, Zimbabwe contractor and exporter payments, 2025 | News reporting | B | Government and export surrender payment delays across 2025 strained contractors and platinum exporters. Relevant to counterparty risk, not to invoice accuracy. |
| S15 | Pratesis, cost per ton article | Vendor analysis | C | PT Bukit Asam mining services costs reached IDR 12.98 trillion in 2025, more than a third of cost of revenue. Contractor services are a material cost pool. |

## Findings

### F1 Cost overruns are systemic, not exceptional

McKinsey measured average overruns of 43 percent across mining projects, and later work put 83 percent of major projects in trouble with capex overruns above 40 percent (S1, S2). The mechanism is not one bad estimate. It is scope, contractor performance, data quality and weak early intervention. For MineAssure the consequence is that a mine already accepts that contractor cost is a live risk and already spends money trying to control it.

### F2 Contractor performance is a recurring cause and a recurring blind spot

The McKinsey cases cite contractor output below plan and contract claims (S1). The Management Controls survey found high satisfaction with contractor management alongside 60 percent of projects behind schedule or over cost (S7). The gap between perceived control and measured outcome is the market opening. Mines believe they have control because they have a system, yet the cost outcome disagrees.

### F3 The data needed to settle a contractor invoice is fragmented

Mining systems were not designed to interoperate (S4), and EY still lists siloed operating models and weak operations to maintenance integration as live problems in 2026 (S3). A single contractor invoice may depend on the contract register, shift logs, fleet telemetry, weighbridge tickets, fuel records and the ERP. Each lives in a different system with a different owner. Every handover is a place where quantity can be lost, duplicated or re-keyed.

### F4 The actual reconciliation is manual and rate card driven

Drilling guidance describes checking each invoice line against a shift record and the rate card in force on the work date, with standby and depth bands called out as dispute sources (S9). Contract mining agreements require monthly reconciliations of work value against advances and tonnage (S10). In practice these reconciliations run in spreadsheets, which is consistent with the wider finance finding that Excel dominates close work (S13).

### F5 Disputes are evidence contests with large stakes

Mining arbitration values are commonly above USD 100 million, with arbitration costs at 2 to 4 percent of the disputed amount (S11). The contract clause in S10 shows the machinery exists precisely because the parties expect disagreement. The side that can produce contemporaneous, attested records at line level has the stronger position. That is a document and provenance problem before it is a legal problem.

### F6 AP control weaknesses are well understood but not mining specific

Duplicate invoices, vendor master gaps, self approval and missing audit trails are the standard AP failure modes (S12). Generic AP automation catches some of them. It does not know a work code, a rate card version, an attested shift or an equipment hour. The mining specific control gap sits between the operational truth and the payment.

### F7 Digital spend is not digital value

EY reports that digital transformation has yet to deliver real productivity gains in mining (S3). The buyer has heard the AI pitch and is skeptical. A product that claims intelligence without a measurable, auditable outcome will be treated as another dashboard. The sell must be proof, not model capability.

### F8 Contractor services are a material cost pool

Mining services at one large coal producer reached more than a third of cost of revenue (S15, vendor analysis). Even if the exact figure needs independent confirmation, the order of magnitude supports the view that contractor cost is worth controlling.

## What the literature does not establish

- The size of recoverable leakage in mining contractor payments. The 5 to 12 percent haulage figure is a vendor claim (S8), not a measurement.
- Willingness to pay for assurance specifically, as distinct from AP automation or fleet monitoring.
- Whether the buyer is the mine, the contractor, or both. The AVA discovery call suggests the mine often pays for operational truth while the contractor wants performance detail.
- Whether operational vendors such as AVA will open their data. Availability of an API is not the same as commercial permission.
- Whether a deterministic assurance layer reduces disputes in practice. That needs a pilot with measured baseline and outcome.

## Implications for MineAssure

1. Lead with auditability and defensibility. The buyer is not short of AI. The buyer is short of proof when a number is questioned.
2. Treat data access as the gating dependency. Without a reliable evidence feed the product is manual CSV assurance, which is still useful but harder to scale.
3. Target the money path. Rate, quantity, duplicate and contract period findings map directly to payable amounts.
4. Design the pilot measurement before the pilot. Baseline dispute count, close time, exception value and recovered or avoided amount are the evidence a buyer will actually accept.
5. Keep the financial categories honest. Potential exposure is not savings, and unverified is not overcharge. The documents already enforce this and it is a selling point to a finance controller.
