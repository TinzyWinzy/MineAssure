import { money } from '../api'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Load } from '../views'
import { AuditTable, InvoiceTable } from '../components/Tables'

export function Overview(p: Props & { open: (id: string) => void }) {
  const { data, error } = useData(`/dashboard?${p.query}`, p.token, p.revision)
  const totals = data?.totals || data || {}
  return (
    <Load error={error} data={data}>
      <div className="metric-grid">
        {[
          ['Invoiced', 'invoiced_amount', 'Submitted contractor costs'],
          ['Provisionally supported', 'supported_amount', 'Calculated from eligible evidence'],
          ['Unverified', 'unverified_amount', 'Evidence or approved terms required'],
          ['Quantified variance', 'quantified_variance', 'Calculated difference, not savings'],
        ].map(([label, key, description]) => (
          <div className={`metric ${key}`} key={key}>
            <span>{label}</span>
            <strong>{money(totals[key])}</strong>
            <small>{description}</small>
          </div>
        ))}
      </div>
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
