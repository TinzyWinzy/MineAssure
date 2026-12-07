import { useState } from 'react'
import { api, download, money } from '../api'
import type { Row } from '../api'
import { ApprovalForm } from '../components/ApprovalForm'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Load } from '../views'
import { OutcomePanel } from '../OutcomePanel'
import { ReconciliationButton } from '../ReconciliationButton'
import { RecordPanel } from '../RecordPanel'

export function InvoiceDetail(p: Props & { id: string; back: () => void }) {
  const { data, error } = useData(`/invoices/${p.id}`, p.token, p.revision)
  const run = data?.current_run
  const [manage, setManage] = useState(false)
  return (
    <>
      <button className="text-link back" onClick={p.back}>
        ← Back to workspace
      </button>
      <Load error={error} data={data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>{data?.supplier_invoice_no}</h2>
              <p>
                {data?.contractor_name || 'Equipment hire'} · {data?.currency || 'USD'}
              </p>
            </div>
            <div className="button-group">
              <Badge>{data?.status}</Badge>
              <button onClick={() => setManage(!manage)}>
                {manage ? 'Close record details' : 'Edit / associations'}
              </button>
              {p.can('ap_analyst') && (
                <ReconciliationButton
                  {...p}
                  disabledReason={
                    run?.results?.some((r: Row) => r.decision)
                      ? 'A finance decision is recorded; the assessed invoice is retained.'
                      : undefined
                  }
                />
              )}
            </div>
          </div>
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable records">
            <table>
              <thead>
                <tr>
                  <th>Line / Work reference</th>
                  <th>Service date</th>
                  <th className="numeric">Quantity</th>
                  <th className="numeric">Billed rate</th>
                  <th className="numeric">Invoiced</th>
                </tr>
              </thead>
              <tbody>
                {(data?.lines || []).map((l: Row) => (
                  <tr key={l.id}>
                    <td>
                      {l.work_code}
                      <small>{l.work_reference || 'No work reference'}</small>
                    </td>
                    <td>{String(l.service_date).slice(0, 10)}</td>
                    <td className="numeric">
                      {l.quantity} {l.unit || ''}
                    </td>
                    <td className="numeric">{money(l.unit_price)}</td>
                    <td className="numeric">{money(l.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        {manage && <RecordPanel {...p} kind="invoices" id={p.id} close={() => setManage(false)} />}
        {!run ? (
          <Empty>
            This invoice has no current assessment. An AP analyst can reconcile it against approved
            terms and attested work.
          </Empty>
        ) : (
          <>
            <OutcomePanel {...p} invoiceId={p.id} run={run} />
            <div className="section-heading">
              <h2>Reconciliation evidence</h2>
              <span className="muted small">
                Rule set {run.rule_set_version || '1.0'} · Current run · Version {run.version || 1}
              </span>
            </div>
            {run.results.map((r: Row) => (
              <section className="panel result-panel" key={r.id + ':' + run.version}>
                <div className="comparison">
                  {[
                    ['Invoiced', 'invoiced_amount', 'Submitted invoice line'],
                    ['Provisionally supported', 'supported_amount', 'Terms × eligible work'],
                    ['Unverified', 'unverified_amount', 'Requires further evidence'],
                    ['Quantified variance', 'quantified_variance', 'Calculated once per line'],
                  ].map(([label, key, sub]) => (
                    <div key={key}>
                      <span>{label}</span>
                      <strong>{money(r[key])}</strong>
                      <small>{sub}</small>
                    </div>
                  ))}
                </div>
                <details>
                  <summary>View calculation and source references</summary>
                  <p className="calculation">{r.explanation}</p>
                  <p className="mono small">
                    Run: {run.id} · Invoice line: {r.invoice_line_id}
                  </p>
                </details>
                <div className="findings">
                  {r.findings.length ? (
                    r.findings.map((f: Row) => (
                      <div className="finding" key={f.id}>
                        <span className="rule">{f.rule_code}</span>
                        <div>
                          <strong>{f.message}</strong>
                          <small>{f.severity} priority · Human determination required</small>
                        </div>
                        {p.can('ap_analyst', 'finance_approver') && (
                          <button
                            disabled={p.busy}
                            onClick={() =>
                              p.act(
                                () => api('/cases', p.token, { ...p.scope, finding_id: f.id }),
                                'Investigation opened in Exceptions.'
                              )
                            }
                          >
                            Investigate
                          </button>
                        )}
                      </div>
                    ))
                  ) : (
                    <p className="muted">
                      No rule exceptions detected. Finance approval is still required.
                    </p>
                  )}
                </div>
                <div className="decision">
                  <div>
                    <span className="muted small">Approved amount</span>
                    <strong>{money(r.approved_amount)}</strong>
                  </div>
                  {p.can('finance_approver') ? (
                    <ApprovalForm {...p} run={run} result={r} />
                  ) : (
                    <p className="muted small">
                      A distinct finance approver authorizes eligible amounts.
                    </p>
                  )}
                </div>
              </section>
            ))}
            {p.can('finance_approver', 'auditor') && (
              <div className="export-callout">
                <div>
                  <h2>Approved costs, ready for finance.</h2>
                  <p>Only approved amounts enter the immutable CSV snapshot.</p>
                </div>
                <button
                  className="primary"
                  disabled={p.busy || !run.results.some((r: Row) => Number(r.approved_amount) > 0)}
                  onClick={() =>
                    p.act(async () => {
                      const batch = await api('/exports', p.token, {
                        ...p.scope,
                        run_id: run.id,
                        idempotency_key: `export-${run.id}`,
                      })
                      await download(
                        `/exports/${batch.id}/download`,
                        p.token,
                        `mineassure-${batch.id}.csv`
                      )
                    }, 'Approved-cost export created and downloaded.')
                  }
                >
                  Export approved costs ↗
                </button>
              </div>
            )}
          </>
        )}
      </Load>
    </>
  )
}
