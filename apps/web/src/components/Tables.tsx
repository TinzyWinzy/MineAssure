import { money } from '../api'
import type { Row } from '../api'
import { Badge, Empty } from '../views'

export function InvoiceTable({
  rows,
  open,
  manage,
}: {
  rows: Row[]
  open: (id: string) => void
  manage?: (id: string) => void
}) {
  return !rows.length ? (
    <Empty>No invoices in this site. Import a synthetic invoice to begin.</Empty>
  ) : (
    <div className="table-wrap cards" tabIndex={0} role="region" aria-label="Invoice records">
      <table>
        <thead>
          <tr>
            <th>Invoice / Contractor</th>
            <th>Status</th>
            <th className="numeric">Invoiced</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td data-label="Invoice / Contractor">
                <button className="link-button" onClick={() => open(r.id)}>
                  {r.supplier_invoice_no}
                </button>
                <small>{r.contractor_name || 'Equipment hire'}</small>
              </td>
              <td data-label="Status">
                <Badge>{r.status}</Badge>
              </td>
              <td data-label="Invoiced" className="numeric">
                {money(r.total ?? r.invoiced_amount, r.currency)}
              </td>
              <td className="actions">
                <button
                  className="row-action"
                  onClick={() => open(r.id)}
                  aria-label={`Review ${r.supplier_invoice_no}`}
                >
                  ↗
                </button>
                {manage && <button onClick={() => manage(r.id)}>Details &amp; edit</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function AuditTable({ rows }: { rows: Row[] }) {
  return !rows.length ? (
    <Empty>No audit events in this site yet.</Empty>
  ) : (
    <div className="table-wrap cards" tabIndex={0} role="region" aria-label="Audit records">
      <table>
        <thead>
          <tr>
            <th>Action</th>
            <th>Actor</th>
            <th>Entity / Reference</th>
            <th>Time</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td data-label="Action">{r.action}</td>
              <td data-label="Actor">{r.actor_email || r.actor_id || 'System'}</td>
              <td data-label="Entity / Reference">
                {r.entity_type}
                <small className="mono">{r.entity_id}</small>
              </td>
              <td data-label="Time">
                {r.created_at ? new Date(r.created_at).toLocaleString('en-ZA') : '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
