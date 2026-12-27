import { money } from '../api'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Load } from '../views'
import { AuditTable, InvoiceTable } from '../components/Tables'

type CoverageRow = {
  line_count?: number
  evidenced_lines?: number
  determined_lines?: number
  approved_lines?: number
  recovered_lines?: number
  disputed_lines?: number
  evidence_coverage_percent?: string
  determination_coverage_percent?: string
  approval_coverage_percent?: string
}

const METRICS: {
  accent: string
  label: string
  key: string
  description: string
}[] = [
  {
    accent: 'invoiced',
    label: 'Invoiced',
    key: 'invoiced_amount',
    description: 'Submitted contractor costs',
  },
  {
    accent: 'supported',
    label: 'Provisionally supported',
    key: 'supported_amount',
    description: 'Calculated from eligible evidence',
  },
  {
    accent: 'unverified',
    label: 'Unverified',
    key: 'unverified_amount',
    description: 'Evidence or approved terms required',
  },
  {
    accent: 'variance',
    label: 'Quantified variance',
    key: 'quantified_variance',
    description: 'Calculated difference, not savings',
  },
]

function CoverageBars({ coverage }: { coverage?: CoverageRow }) {
  const total = coverage?.line_count ?? 0
  const rows = [
    {
      label: 'Evidence',
      percent: Number(coverage?.evidence_coverage_percent ?? 0),
      counted: coverage?.evidenced_lines ?? 0,
    },
    {
      label: 'Determination',
      percent: Number(coverage?.determination_coverage_percent ?? 0),
      counted: coverage?.determined_lines ?? 0,
    },
    {
      label: 'Approval',
      percent: Number(coverage?.approval_coverage_percent ?? 0),
      counted: coverage?.approved_lines ?? 0,
    },
  ]
  return (
    <div className="coverage-bars" role="group" aria-label="Coverage denominators">
      {rows.map((row) => (
        <div className="coverage-row" key={row.label}>
          <span className="coverage-label">{row.label}</span>
          <span className="coverage-track" aria-hidden="true">
            <span className="coverage-fill" style={{ width: `${Math.min(100, row.percent)}%` }} />
          </span>
          <span className="coverage-val">
            {row.counted}/{total} · {row.percent.toFixed(2)}%
          </span>
        </div>
      ))}
    </div>
  )
}

export function Overview(p: Props & { open: (id: string) => void }) {
  const { data, error } = useData(`/dashboard?${p.query}`, p.token, p.revision)
  const totals = data?.totals || data || {}
  const coverage = data?.coverage
  const invoiced = Number(totals.invoiced_amount || 0)
  return (
    <Load error={error} data={data}>
      <div className="metric-grid">
        {METRICS.map((metric) => {
          const value = Number(totals[metric.key] || 0)
          const share = invoiced > 0 ? (value / invoiced) * 100 : 0
          return (
            <div className={`metric ${metric.accent}`} key={metric.key}>
              <span>{metric.label}</span>
              <strong>{money(totals[metric.key])}</strong>
              <small>
                {metric.description}
                <span className="metric-share">
                  {invoiced > 0 ? `${share.toFixed(1)}% of invoiced` : '—'}
                </span>
              </small>
            </div>
          )
        })}
      </div>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Assurance coverage</h2>
            <p>
              Coverage denominators include every assessed line, including unassessed ones, so the
              percentages cannot be inflated by omitting work.
            </p>
          </div>
          <span className="count">{coverage?.line_count ?? 0} assessed lines</span>
        </div>
        <div className="coverage-grid">
          <CoverageBars coverage={coverage} />
          <div className="status-strip" role="list" aria-label="Line status summary">
            <div className="status-chip" role="listitem">
              <span>Open disputes</span>
              <strong>{coverage?.disputed_lines ?? 0}</strong>
            </div>
            <div className="status-chip" role="listitem">
              <span>Approved lines</span>
              <strong>{coverage?.approved_lines ?? 0}</strong>
            </div>
            <div className="status-chip" role="listitem">
              <span>Recovered lines</span>
              <strong>{coverage?.recovered_lines ?? 0}</strong>
            </div>
            <div className="status-chip muted" role="listitem">
              <span>Undetermined</span>
              <strong>
                {Math.max(0, (coverage?.line_count ?? 0) - (coverage?.determined_lines ?? 0))}
              </strong>
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Assurance measures</h2>
            <p>
              Potential discrepancy is not a confirmed loss. Reversals are approval corrections, not
              recoveries. Confirmed incorrect charges and credits or recoveries are not tracked as
              separate evidenced events in this system.
            </p>
          </div>
          <span className="count">{data?.open_disputes ?? 0} open disputes</span>
        </div>
        <div
          className="table-wrap"
          tabIndex={0}
          role="region"
          aria-label="Assurance measures by currency"
        >
          <table>
            <thead>
              <tr>
                <th>Currency</th>
                <th>Potential discrepancy</th>
                <th>Payment adjustments</th>
                <th>Reversed amount</th>
                <th>Confirmed incorrect charges</th>
                <th>Credits or recoveries</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data?.measures_by_currency || {}).map(
                ([currency, row]: [string, any]) => (
                  <tr key={currency}>
                    <td>{currency}</td>
                    <td className="numeric">{money(row.potential_discrepancy_value, currency)}</td>
                    <td className="numeric">{money(row.payment_adjustments, currency)}</td>
                    <td className="numeric">{money(row.reversed_amount, currency)}</td>
                    <td>
                      {row.confirmed_incorrect_charges == null
                        ? 'Not tracked'
                        : money(row.confirmed_incorrect_charges, currency)}
                    </td>
                    <td>
                      {row.credits_or_recoveries == null
                        ? 'Not tracked'
                        : money(row.credits_or_recoveries, currency)}
                    </td>
                  </tr>
                )
              )}
            </tbody>
          </table>
        </div>
      </section>

      {!!data?.trends?.length && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Assurance trends</h2>
              <p>Monthly invoiced, supported, approved and reversed totals by currency.</p>
            </div>
            <a className="text-link" href="#Invoices">
              Invoice detail ↗
            </a>
          </div>
          <div
            className="table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Assurance trends by month"
          >
            <table>
              <thead>
                <tr>
                  <th>Month</th>
                  <th>Currency</th>
                  <th>Invoiced</th>
                  <th>Supported</th>
                  <th>Approved</th>
                  <th>Reversed</th>
                </tr>
              </thead>
              <tbody>
                {data.trends.map((row: any) => (
                  <tr key={`${row.month}-${row.currency}`}>
                    <td>{row.month}</td>
                    <td>{row.currency}</td>
                    <td className="numeric">{money(row.invoiced_amount, row.currency)}</td>
                    <td className="numeric">{money(row.supported_amount, row.currency)}</td>
                    <td className="numeric">{money(row.approved_amount, row.currency)}</td>
                    <td className="numeric">{money(row.reversed_amount, row.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div className="overview-grid">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Invoice workbench</h2>
              <p>One current assessment per invoice.</p>
            </div>
            <a className="text-link" href="#Invoices">
              All invoices ↗
            </a>
          </div>
          <InvoiceTable rows={data?.invoices || []} open={p.open} />
        </section>
        <section className="assurance-panel">
          <span className="eyebrow">The assurance chain</span>
          <h2>
            Proof before
            <br />
            approved actuals.
          </h2>
          <ol>
            <li>
              <span>01</span>
              <div>
                Approved contract<small>Effective terms and hourly rates</small>
              </div>
            </li>
            <li>
              <span>02</span>
              <div>
                Verified work<small>Independent evidence and quantities</small>
              </div>
            </li>
            <li>
              <span>03</span>
              <div>
                Human review<small>Scoped finance authorization</small>
              </div>
            </li>
          </ol>
          <div className="approved-total">
            <span>Approved actuals</span>
            <strong>{money(totals.approved_amount)}</strong>
          </div>
          <a href="#Approvals">Review eligible amounts →</a>
        </section>
      </div>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Recent activity</h2>
            <p>Decisions with a traceable source.</p>
          </div>
          <a className="text-link" href="#Audit">
            Audit history ↗
          </a>
        </div>
        <AuditTable rows={data?.recent_audit || []} />
      </section>
    </Load>
  )
}
