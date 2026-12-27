import { useState } from 'react'
import { api, money } from '../api'
import type { Row } from '../api'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Load } from '../views'

const DISPOSITION_ORDER: Record<string, number> = {
  accepted: 0,
  adjusted: 1,
  disputed: 2,
  awaiting_evidence: 3,
  unresolved: 4,
}

export function PaymentAssurance(p: Props) {
  const { data, error } = useData(`/payment-assurance/report?${p.query}`, p.token, p.revision)
  const [filter, setFilter] = useState('all')
  const rows: Row[] = Array.isArray(data?.disposition) ? data?.disposition : []
  const filtered = filter === 'all' ? rows : rows.filter((r) => r.disposition === filter)
  const coverage = data?.coverage || {}
  const totalsByCurrency = data?.totals_by_currency || {}
  const dispositionByStatus = data?.disposition_by_status || {}

  return (
    <>
      {error && (
        <div role="alert" className="error">
          {error}
        </div>
      )}
      <Load error={error} data={data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Payment assurance register</h2>
              <p>
                One PRD assessment status and one disposition per scoped invoice line. Approved
                amounts are reviewed costs; payment remains external.
              </p>
            </div>
            <span className="count">{coverage.line_count ?? 0} assessed lines</span>
          </div>
          <div className="toolbar">
            <label className="search">
              <span aria-hidden="true">⌕</span>
              <select
                aria-label="Filter by disposition"
                value={filter}
                onChange={(e) => setFilter(e.target.value as string)}
              >
                <option value="all">All dispositions</option>
                {Object.keys(dispositionByStatus).map((s) => (
                  <option key={s} value={s}>
                    {s.replaceAll('_', ' ')}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {!rows.length ? (
            <Empty>
              No assessed invoice lines in this site. Run a trusted reconciliation to populate the
              register.
            </Empty>
          ) : (
            <div
              className="table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Payment assurance disposition register"
            >
              <table>
                <thead>
                  <tr>
                    <th>Invoice / line</th>
                    <th>Work code</th>
                    <th className="numeric">Invoiced</th>
                    <th className="numeric">Supported</th>
                    <th className="numeric">Unverified</th>
                    <th className="numeric">Approved</th>
                    <th className="numeric">Reversed</th>
                    <th className="numeric">Net approved</th>
                    <th>Assessment</th>
                    <th>Disposition</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered
                    .slice()
                    .sort(
                      (a, b) =>
                        (DISPOSITION_ORDER[a.disposition as string] ?? 99) -
                        (DISPOSITION_ORDER[b.disposition as string] ?? 99)
                    )
                    .map((r) => (
                      <tr key={r.invoice_line_id as string}>
                        <td>
                          {r.supplier_invoice_no}
                          <small>
                            {r.work_code} · {r.line_no}
                          </small>
                        </td>
                        <td>{r.work_code}</td>
                        <td className="numeric">{money(r.invoiced_amount, r.currency)}</td>
                        <td className="numeric">{money(r.supported_amount, r.currency)}</td>
                        <td className="numeric">{money(r.unverified_amount, r.currency)}</td>
                        <td className="numeric">{money(r.approved_amount, r.currency)}</td>
                        <td className="numeric">{money(r.reversed_amount, r.currency)}</td>
                        <td className="numeric">{money(r.net_approved_amount, r.currency)}</td>
                        <td>
                          <Badge>{r.assessment_status}</Badge>
                        </td>
                        <td>
                          <Badge>{r.disposition}</Badge>
                        </td>
                        <td>
                          {r.dispute && r.dispute.status !== 'resolved' && (
                            <button
                              onClick={() =>
                                p.act(
                                  () =>
                                    api(`/disputes/${r.dispute.id}/transition`, p.token, {
                                      status: 'under_review',
                                      expected_revision: 1,
                                    }),
                                  'Dispute moved to under review.'
                                )
                              }
                            >
                              Review dispute
                            </button>
                          )}
                          {!r.dispute && <span className="muted">No open dispute</span>}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Coverage by currency</h2>
              <p>Assessment coverage denominators include unassessed lines.</p>
            </div>
          </div>
          <div
            className="table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Coverage and totals by currency"
          >
            <table>
              <thead>
                <tr>
                  <th>Currency</th>
                  <th className="numeric">Invoiced</th>
                  <th className="numeric">Supported</th>
                  <th className="numeric">Variance</th>
                  <th className="numeric">Approved</th>
                  <th className="numeric">Reversed</th>
                  <th className="numeric">Net</th>
                  <th className="numeric">Evidence coverage</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(totalsByCurrency as Record<string, Row>).map(([currency, row]) => (
                  <tr key={currency}>
                    <td>{currency}</td>
                    <td className="numeric">{money(row.invoiced_amount, currency)}</td>
                    <td className="numeric">{money(row.supported_amount, currency)}</td>
                    <td className="numeric">{money(row.quantified_variance, currency)}</td>
                    <td className="numeric">{money(row.approved_amount, currency)}</td>
                    <td className="numeric">{money(row.reversed_amount, currency)}</td>
                    <td className="numeric">{money(row.net_approved_amount, currency)}</td>
                    <td className="numeric">{coverage.evidence_coverage_percent ?? '0.00'}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Disposition by status</h2>
              <p>Lines grouped by their derived payable disposition.</p>
            </div>
          </div>
          <div
            className="table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Disposition counts by status"
          >
            <table>
              <thead>
                <tr>
                  <th>Disposition</th>
                  <th className="numeric">Lines</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(dispositionByStatus as Record<string, Row>).map(([status, row]) => (
                  <tr key={status}>
                    <td>{status.replaceAll('_', ' ')}</td>
                    <td className="numeric">{row.line_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Scope and limitations</h2>
              <p>{data?.scope_and_limitations?.non_authorisation_statement || ''}</p>
            </div>
          </div>
          <dl className="limitations">
            <dt>Supported amounts</dt>
            <dd>
              Require an approved contract version effective on the service date and uniquely
              allocated attested evidence. Planned work package quantity does not price a line.
            </dd>
            <dt>Missing evidence</dt>
            <dd>
              Stays unverified and is never treated as a proven overcharge. Lines without a current
              trusted run remain in the register as awaiting evidence.
            </dd>
            <dt>Credited or recovered</dt>
            <dd>
              No payment or credit receipt is modelled. Approved reversals are approval corrections
              and are reported separately.
            </dd>
          </dl>
        </section>
      </Load>
    </>
  )
}
