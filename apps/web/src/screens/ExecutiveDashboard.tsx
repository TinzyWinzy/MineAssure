import { api, money } from '../api'
import type { Row } from '../api'
import type { Props } from '../hooks'
import { useRemote } from '../useRemote'
import { Badge, Empty, Load } from '../views'

export function ExecutiveDashboard(p: Props & { open: (id: string) => void }) {
  const { data, error } = useRemote(
    `/assurance/executive-dashboard?${p.query}`,
    p.token,
    p.revision
  )
  const currencies = Object.entries((data?.totals_by_currency || {}) as Record<string, Row>)

  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>Executive Expenditure Assurance</h2>
          <p>
            How much of our expenditure can we substantiate? Separated by currency with zero
            double-counting.
          </p>
        </div>
        {p.can('tenant_admin') && (
          <button
            disabled={p.busy}
            onClick={() =>
              p.act(
                () => api('/demo/sa-drilling-benchmark/seed', p.token, p.scope),
                'Synthetic SA drilling benchmark loaded (demo data only).'
              )
            }
          >
            Load SA Drilling Benchmark (Demo)
          </button>
        )}
      </div>

      <Load error={error} data={data}>
        {!currencies.length ? (
          <Empty>No invoiced or assessed expenditure recorded for this site yet.</Empty>
        ) : (
          currencies.map(([currency, t]) => (
            <div key={currency} style={{ marginBottom: '1.5rem' }}>
              <h3>Position — {currency}</h3>
              <div className="metric-grid">
                <div className="metric">
                  <span>Invoiced</span>
                  <strong>{money(t.invoiced, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Supported</span>
                  <strong>{money(t.supported, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Unverified (awaiting evidence)</span>
                  <strong>{money(t.unverified, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Quantified variance</span>
                  <strong>{money(t.quantified_variance, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Approved</span>
                  <strong>{money(t.approved, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Pending approval</span>
                  <strong>{money(t.pending_approval, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Disputed</span>
                  <strong>{money(t.disputed, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Reversed approvals</span>
                  <strong>{money(t.reversed, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Confirmed recoveries</span>
                  <strong>{money(t.confirmed_recoveries, currency)}</strong>
                </div>
                <div className="metric">
                  <span>Confirmed avoided spend</span>
                  <strong>{money(t.confirmed_avoided, currency)}</strong>
                </div>
              </div>
            </div>
          ))
        )}

        {data?.coverage && (
          <div className="metric-grid" style={{ marginBottom: '1.5rem' }}>
            <div className="metric">
              <span>Evidence completeness</span>
              <strong>{data.coverage.completeness_pct}%</strong>
            </div>
            <div className="metric">
              <span>Verified lines</span>
              <strong>
                {data.coverage.verified_lines} / {data.coverage.total_lines}
              </strong>
            </div>
            <div className="metric">
              <span>Approvals awaiting action</span>
              <strong>{data.coverage.approvals_awaiting_action}</strong>
            </div>
            <div className="metric">
              <span>Open disputes</span>
              <strong>{data.coverage.open_disputes}</strong>
            </div>
          </div>
        )}

        {data?.what_requires_attention?.length > 0 && (
          <div style={{ marginBottom: '1.5rem' }}>
            <h3>What Requires Attention</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Invoice / Reference</th>
                    <th>Findings</th>
                    <th className="numeric">Unverified</th>
                    <th className="numeric">Variance</th>
                    <th>Criteria</th>
                    <th className="numeric">Age (d)</th>
                    <th className="numeric">Score</th>
                  </tr>
                </thead>
                <tbody>
                  {data.what_requires_attention.map((item: Row) => (
                    <tr key={item.invoice_line_id}>
                      <td>
                        <button className="link-button" onClick={() => p.open(item.invoice_id)}>
                          {item.supplier_invoice_no}
                        </button>
                        <small>{item.work_reference || 'Line item'}</small>
                      </td>
                      <td>{(item.findings || []).join(', ') || 'None'}</td>
                      <td className="numeric">{money(item.unverified_amount, item.currency)}</td>
                      <td className="numeric">{money(item.quantified_variance, item.currency)}</td>
                      <td>
                        {(item.criteria || []).map((c: string) => (
                          <Badge key={c}>{c}</Badge>
                        ))}
                      </td>
                      <td className="numeric">{item.age_days}</td>
                      <td className="numeric">{item.priority_score}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {data?.exposure_by_contractor?.length > 0 && (
          <div style={{ marginBottom: '1.5rem' }}>
            <h3>Exposure by Contractor</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Contractor</th>
                    <th className="numeric">Invoiced</th>
                    <th className="numeric">Supported</th>
                    <th className="numeric">Unverified</th>
                    <th className="numeric">Variance</th>
                    <th className="numeric">Substantiated</th>
                  </tr>
                </thead>
                <tbody>
                  {data.exposure_by_contractor.map((row: Row) => (
                    <tr key={`${row.label}-${row.currency}`}>
                      <td>{row.label}</td>
                      <td className="numeric">{money(row.invoiced, row.currency)}</td>
                      <td className="numeric">{money(row.supported, row.currency)}</td>
                      <td className="numeric">{money(row.unverified, row.currency)}</td>
                      <td className="numeric">{money(row.quantified_variance, row.currency)}</td>
                      <td className="numeric">{row.substantiation_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {data?.exposure_by_work_type?.length > 0 && (
          <div style={{ marginBottom: '1.5rem' }}>
            <h3>Exposure by Work Type</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Work Type</th>
                    <th className="numeric">Invoiced</th>
                    <th className="numeric">Supported</th>
                    <th className="numeric">Unverified</th>
                    <th className="numeric">Variance</th>
                  </tr>
                </thead>
                <tbody>
                  {data.exposure_by_work_type.map((row: Row) => (
                    <tr key={`${row.label}-${row.currency}`}>
                      <td>{row.label}</td>
                      <td className="numeric">{money(row.invoiced, row.currency)}</td>
                      <td className="numeric">{money(row.supported, row.currency)}</td>
                      <td className="numeric">{money(row.unverified, row.currency)}</td>
                      <td className="numeric">{money(row.quantified_variance, row.currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <p className="note">{data?.methodology_note}</p>
      </Load>
    </section>
  )
}
