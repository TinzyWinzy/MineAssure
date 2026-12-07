import { useState } from 'react'
import { api, download, money } from '../api'
import type { Row } from '../api'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Field, Load } from '../views'

const NEXT: Record<string, string[]> = {
  open: ['evidence_requested', 'under_review', 'escalated', 'withdrawn'],
  evidence_requested: ['under_review', 'escalated', 'withdrawn'],
  under_review: ['resolved', 'escalated', 'withdrawn'],
  escalated: ['under_review', 'resolved', 'withdrawn'],
  resolved: [],
  withdrawn: [],
}

export function Disputes(p: Props) {
  const { data, error } = useData(`/disputes?${p.query}`, p.token, p.revision)
  const rows: Row[] = Array.isArray(data) ? data : []
  return (
    <>
      {p.can('ap_analyst', 'finance_approver', 'tenant_admin') && <OpenDispute p={p} />}
      <Load error={error} data={data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Dispute register</h2>
              <p>Contractor disagreements with a recorded state and resolution.</p>
            </div>
            <span className="count">{rows.length} records</span>
          </div>
          {!rows.length ? (
            <Empty>No disputes in this site. Record one against an invoice line.</Empty>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Dispute records">
              <table>
                <thead>
                  <tr>
                    <th>Invoice / line</th>
                    <th>Counterparty</th>
                    <th className="numeric">Amount</th>
                    <th>Status</th>
                    <th>Grounds</th>
                    <th>Opened</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id}>
                      <td>
                        {r.supplier_invoice_no || r.invoice_id}
                        <small>
                          {r.work_code} · {r.invoice_line_id}
                        </small>
                      </td>
                      <td>{r.counterparty}</td>
                      <td className="numeric">{money(r.amount)}</td>
                      <td>
                        <Badge>{r.status}</Badge>
                        {r.resolution && <small>{r.resolution}</small>}
                      </td>
                      <td>
                        <small>{r.grounds}</small>
                      </td>
                      <td>
                        <small>
                          {r.opened_at
                            ? new Date(r.opened_at).toLocaleString('en-ZA')
                            : 'Not recorded'}
                        </small>
                      </td>
                      <td>
                        <DisputeAction p={p} dispute={r} />
                        <button
                          onClick={() =>
                            p.act(
                              () =>
                                download(
                                  `/disputes/${r.id}/bundle`,
                                  p.token,
                                  `dispute-${r.id}.json`
                                ),
                              'Dispute evidence bundle downloaded.'
                            )
                          }
                        >
                          Evidence bundle
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </Load>
    </>
  )
}

function OpenDispute({ p }: { p: Props }) {
  const { data } = useData(`/invoices?${p.query}`, p.token, p.revision)
  const invoices: Row[] = Array.isArray(data) ? data : []
  const [invoiceId, setInvoiceId] = useState('')
  return (
    <section className="panel form-panel">
      <div className="panel-heading">
        <div>
          <h2>Record a contractor dispute</h2>
          <p>Link the disagreement to one invoice line. It does not change an approved amount.</p>
        </div>
      </div>
      <Field label="Invoice">
        <select value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)}>
          <option value="">Select an invoice</option>
          {invoices.map((invoice: Row) => (
            <option key={invoice.id} value={invoice.id}>
              {invoice.supplier_invoice_no} · {money(invoice.total)}
            </option>
          ))}
        </select>
      </Field>
      {invoiceId && <DisputeForm key={invoiceId} p={p} invoiceId={invoiceId} />}
    </section>
  )
}

function DisputeForm({ p, invoiceId }: { p: Props; invoiceId: string }) {
  const { data } = useData(`/invoices/${invoiceId}`, p.token, p.revision)
  const lines: Row[] = data?.lines || []
  const [lineId, setLineId] = useState(lines[0]?.id || '')
  const selected = lines.find((line: Row) => line.id === lineId)
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        const form = e.currentTarget
        const values = Object.fromEntries(new FormData(form))
        p.act(async () => {
          await api('/disputes', p.token, {
            org_id: p.scope.org_id,
            site_id: p.scope.site_id,
            ...values,
          })
          form.reset()
        }, 'Dispute recorded in the register.')
      }}
    >
      <div className="form-grid">
        <Field label="Invoice line">
          <select
            name="invoice_line_id"
            value={lineId}
            onChange={(e) => setLineId(e.target.value)}
            required
          >
            {lines.map((line: Row) => (
              <option key={line.id} value={line.id}>
                {line.work_code} · {line.quantity} {line.unit} · {money(line.amount)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Counterparty">
          <input name="counterparty" required maxLength={200} placeholder="Contractor entity" />
        </Field>
        <Field label="Disputed amount (USD)">
          <input
            name="amount"
            type="number"
            min="0.01"
            step="0.01"
            max={selected ? Number(selected.amount) : undefined}
            required
          />
        </Field>
        <Field label="Due date">
          <input name="due_at" type="date" />
        </Field>
        <Field label="Grounds">
          <input
            name="grounds"
            required
            minLength={3}
            maxLength={4000}
            placeholder="What the contractor contests"
          />
        </Field>
      </div>
      <div className="form-actions">
        <p className="muted small">
          The amount cannot exceed the invoice line. Resolving a dispute records a reason, not an
          automatic payment adjustment.
        </p>
        <button className="primary" disabled={p.busy || !lines.length}>
          Record dispute
        </button>
      </div>
    </form>
  )
}

function DisputeAction({ p, dispute }: { p: Props; dispute: Row }) {
  const next = NEXT[dispute.status] || []
  const [target, setTarget] = useState('')
  if (!next.length) return <span className="muted">Closed</span>
  if (!p.can('ap_analyst', 'finance_approver', 'tenant_admin'))
    return <span className="muted">No action</span>
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const resolution = String(new FormData(e.currentTarget).get('resolution') || '')
        p.act(
          async () => {
            await api(`/disputes/${dispute.id}/transition`, p.token, {
              status: target,
              expected_revision: dispute.revision,
              resolution: resolution || null,
            })
            setTarget('')
          },
          `Dispute moved to ${target.replaceAll('_', ' ')}.`
        )
      }}
    >
      <select
        aria-label="Next dispute state"
        value={target}
        onChange={(e) => setTarget(e.target.value)}
        required
      >
        <option value="">Next state</option>
        {next.map((state) => (
          <option key={state} value={state}>
            {state.replaceAll('_', ' ')}
          </option>
        ))}
      </select>
      {target === 'resolved' && (
        <input name="resolution" required minLength={3} placeholder="Resolution reason" />
      )}
      <button disabled={p.busy || !target}>Apply</button>
    </form>
  )
}
