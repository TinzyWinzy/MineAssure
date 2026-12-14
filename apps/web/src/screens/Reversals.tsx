import { useState } from 'react'
import { api, money } from '../api'
import type { Row } from '../api'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Field, Load } from '../views'

export function Reversals(p: Props) {
  const { data, error } = useData(`/reversals?${p.query}`, p.token, p.revision)
  const rows: Row[] = Array.isArray(data) ? data : []
  const pending = rows.filter((r) => r.status === 'requested').length
  return (
    <>
      {p.can('finance_approver') && <RequestReversal p={p} />}
      <Load error={error} data={data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Reversal ledger</h2>
              <p>Append-only corrections. The original approval and export are never edited.</p>
            </div>
            <span className="count">
              {rows.length} records · {pending} awaiting decision
            </span>
          </div>
          {!rows.length ? (
            <Empty>No reversals in this site. Request one from an approved invoice line.</Empty>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Reversal records">
              <table>
                <thead>
                  <tr>
                    <th>Approval</th>
                    <th className="numeric">Amount</th>
                    <th>Status</th>
                    <th>Requested</th>
                    <th>Decision</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{r.approval_id}</td>
                      <td className="numeric">{money(r.amount, r.currency)}</td>
                      <td>
                        <Badge>{r.status}</Badge>
                        <small>{r.reason}</small>
                      </td>
                      <td>
                        {r.requested_by}
                        <small>
                          {r.requested_at
                            ? new Date(r.requested_at).toLocaleString('en-ZA')
                            : 'Not recorded'}
                        </small>
                      </td>
                      <td>
                        {r.decided_by || 'Pending'}
                        {r.decision_reason && <small>{r.decision_reason}</small>}
                      </td>
                      <td>
                        <Decision p={p} reversal={r} />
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

function RequestReversal({ p }: { p: Props }) {
  const { data } = useData(`/approvals?${p.query}`, p.token, p.revision)
  const approvals: Row[] = (Array.isArray(data) ? data : []).filter(
    (a: Row) => a.decision === 'approved'
  )
  const [approvalId, setApprovalId] = useState('')
  const selected = approvals.find((a: Row) => a.id === approvalId)
  return (
    <section className="panel form-panel">
      <div className="panel-heading">
        <div>
          <h2>Request a reversal</h2>
          <p>Correct an approved amount without editing the original decision.</p>
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const form = e.currentTarget
          const body = Object.fromEntries(new FormData(form))
          p.act(async () => {
            await api('/reversals', p.token, body)
            form.reset()
            setApprovalId('')
          }, 'Reversal requested for decision.')
        }}
      >
        <div className="form-grid">
          <Field label="Approved invoice line">
            <select
              name="approval_id"
              value={approvalId}
              onChange={(e) => setApprovalId(e.target.value)}
              required
            >
              <option value="">Select an approval</option>
              {approvals.map((a: Row) => (
                <option key={a.id} value={a.id}>
                  {a.invoice_line_id} · {money(a.amount)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Reversal amount (USD)">
            <input
              name="amount"
              type="number"
              min="0.01"
              step="0.01"
              max={selected ? Number(selected.amount) : undefined}
              required
            />
          </Field>
          <Field label="Reason">
            <input
              name="reason"
              required
              minLength={3}
              maxLength={2000}
              placeholder="Why the original decision must be corrected"
            />
          </Field>
        </div>
        <div className="form-actions">
          <p className="muted small">
            The original approver, the invoice preparer and the evidence attester cannot request or
            decide a reversal.
          </p>
          <button className="primary" disabled={p.busy || !approvalId}>
            Request reversal
          </button>
        </div>
      </form>
    </section>
  )
}

function Decision({ p, reversal }: { p: Props; reversal: Row }) {
  const [decision, setDecision] = useState<'approved' | 'rejected' | null>(null)
  if (reversal.status !== 'requested')
    return <span className="muted">Recorded {reversal.status}</span>
  if (!p.can('finance_approver')) return <span className="muted">Finance approver required</span>
  if (!decision)
    return (
      <div className="button-group">
        <button onClick={() => setDecision('approved')}>Approve</button>
        <button onClick={() => setDecision('rejected')}>Reject</button>
      </div>
    )
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const reason = String(new FormData(e.currentTarget).get('reason') || '')
        p.act(async () => {
          await api(`/reversals/${reversal.id}/decide`, p.token, { decision, reason })
          setDecision(null)
        }, `Reversal ${decision}.`)
      }}
    >
      <input
        name="reason"
        required
        minLength={3}
        maxLength={2000}
        placeholder={`Reason to ${decision} the reversal`}
      />
      <button className="primary" disabled={p.busy}>
        Confirm {decision}
      </button>
      <button type="button" onClick={() => setDecision(null)}>
        Cancel
      </button>
    </form>
  )
}
