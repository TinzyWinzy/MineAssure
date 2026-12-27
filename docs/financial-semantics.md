# Financial semantics for the synthetic hourly-hire pilot

Currency: one of USD, ZAR, AUD, AED, JPY or ZWG, set on the contract and inherited by its invoices. Governed units are hour, day, shift, tonne, metre, cubic metre, sample and trip, with no conversion between units. Financial calculations use Python `Decimal`, PostgreSQL NUMERIC and integer minor units in exports. Browser formatting does not determine payable amounts. Explicit minimum quantity and tax basis decomposition are supported only where selected on the contract version. Standby is priced only as a separate explicit work code rate line with attested standby records. Retention, escalation, foreign exchange and complex variations remain outside the supported policy until explicitly implemented and tested.

## Currencies and minor units

| Currency | Minor units | Note |
| --- | --- | --- |
| USD, ZAR, AUD, AED, ZWG | 2 | Integer minor unit is one hundredth |
| JPY | 0 | Integer minor unit is one yen, there is no fractional yen |

Rules. An invoice inherits its contract's currency and can never disagree with it. A contract revision keeps the currency, changing currency is a new contract. The engine quantizes payable amounts to the currency's exponent, so a yen amount never carries hidden fractions. An export expresses each approved amount in that currency's minor units, which is why the exponent is looked up rather than assumed to be two.

The per-line finance authority of 50,000 is applied in the invoice currency with no foreign exchange conversion. That is a policy gap, not an exchange rate. A customer that operates across currencies must define its authority limits and any FX policy before a pilot uses more than one.

| Category | Meaning |
| --- | --- |
| Invoiced | Invoice quantity multiplied by invoice rate under the supported pricing policy. |
| Provisionally supported | Amount linked to attested eligible evidence and an approved effective contract rate. It remains subject to human approval. |
| Unverified | Amount whose support cannot be determined because evidence, authorization or matching is missing or conflicting. It is not a proven overcharge. |
| Quantified variance | A single nonnegative comparison between billed and determined supported amounts. Rule warnings are never summed to produce exposure. |
| Approved | Explicit amount accepted by an authorized distinct finance actor, within eligible bounds and authority. |
| Confirmed adjustment | A separately recorded agreed correction. It must not be inferred from an alert. |
| Recovered cash | Separately evidenced receipt or recovery. The current pilot does not claim this metric. |

## Governed units and evidence categories

Units carry a dimension for governance reporting, namely duration for hour, day and shift, mass for tonne, length for metre, volume for cubic metre, and count for sample and trip. Dimension never authorises conversion. A day invoice against an hour contract rate stays unverified because no conversion factor policy exists.

Evidence categories are operational record, shift record, equipment hours, drill log, sample dispatch, weighbridge ticket, timesheet, dispatch extract, production record, activity log and finance record. Category describes the record supplied and never proves quantity. Independent attestation remains the control that can turn a record into payment evidence.

## Contract lifecycle

Contract versions move through draft and under review before distinct approval activates them. Active versions are payable. Suspended, expired and archived versions are excluded from reconciliation selection even where their stored approval status remains approved for historical traceability. Reactivation from suspended requires a distinct actor from the version creator.

## Pricing policies

Minimum quantity applies only where the rate line explicitly selects it and a minimum quantity is present. With attested evidence present, supported quantity rises to the minimum but never above the invoiced quantity or the contract cap. The engine records an informational R009 finding and suppresses the quantity shortfall finding for the covered portion. Without attestation or without the explicit flag, a minimum value changes nothing.

Standby is priced only through a separate explicit standby work code rate line supported by attested standby records under that work code. A standby rate stored on a productive rate line is metadata and does not reprice productive hours.

Tax treatment is selected per contract version as none, inclusive or exclusive with a percentage rate. Decomposition is reporting only and does not change supported, approved or exported amounts, which remain on the invoice basis. Inclusive supported amounts decompose into ex tax amount by dividing by one plus the tax fraction. Exclusive supported amounts add a separately reported tax amount. The basis must be agreed with the pilot customer because the same numeric rate carries opposite meanings under the two treatments.

## Golden arithmetic

Scenario A: 160 × $250 = $40,000 invoiced. Independently attested 145 × approved $240 = $34,800 provisionally supported. The discrepancy is $5,200, once, even though both rate and quantity rules fire. A review can approve part of the $34,800; export contains only that decision amount.

Scenario B: 10 × $240 = $2,400, with no supporting evidence. All $2,400 is unverified. Quantified variance is undetermined (a numeric zero is only a storage representation with that interpretation). Approved amount is zero until adequate evidence and a new eligible run exist.

## Invariants

Approved amounts cannot be negative, exceed the invoiced/eligible amount or include an unresolved unverified portion. An evidence quantity cannot be reserved or consumed twice. A newer reconciliation cannot silently change an older snapshot; stale decisions fail. An export repeats the immutable approved decision snapshot, not a live recalculation. Repeated requests must not create additional postings. A suspected duplicate candidate is an investigation trigger under rule R003. It carries no quantified amount, it does not change supported or unverified amounts and it must never be reported as a saving or a proven duplicate payment.

Amounts must round using the documented server policy at the currency boundary; inspect `app/engine.py` and automated tests for the currently executed rounding mode. No customer tolerance, tax or rounding assumption should be inferred from the simple example.
