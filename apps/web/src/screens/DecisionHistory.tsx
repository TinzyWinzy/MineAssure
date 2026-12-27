import { useState } from 'react'
import { api, download, money } from '../api'
import type { Row } from '../api'
import type { Props } from '../hooks'
import { useRemote } from '../useRemote'
import { Badge, Empty, Load } from '../views'

export function DecisionHistory(p: Props) {
  const { data: runs, error } = useRemote(`/decision-history?${p.query}`, p.token, p.revision)
  const [selectedRun, setSelectedRun] = useState<string>('')
  const [prevRun, setPrevRun] = useState<string>('')
  const [currRun, setCurrRun] = useState<string>('')
  const [comparison, setComparison] = useState<Row | null>(null)
  const [detail, setDetail] = useState<Row | null>(null)
  const [localError, setLocalError] = useState('')
  const [tab, setTab] = useState<'history' | 'changed'>('history')

  async function openRun(runId: string) {
    setSelectedRun(runId)
    setLocalError('')
    try {
      const data = await api(`/decision-history/${runId}`, p.token)
      setDetail(data)
    } catch (e) {
      setLocalError((e as Error).message)
    }
  }

  async function runCompare() {
    if (!prevRun || !currRun) return
    setLocalError('')
    try {
      const data = await api(
        `/assessments/compare?previous_run_id=${encodeURIComponent(prevRun)}&current_run_id=${encodeURIComponent(currRun)}`,
        p.token
      )
      setComparison(data)
    } catch (e) {
      setLocalError((e as Error).message)
    }
  }

  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>{tab === 'history' ? 'Decision History' : 'What Changed'}</h2>
          <p>
            {tab === 'history'
              ? 'Reconstruct any historical assessment directly from its frozen snapshot and verify hash integrity.'
              : 'Compare any two compatible reconciliation runs with traceable explanations for every financial movement.'}
          </p>
        </div>
        <div className="button-group">
          <button className={tab === 'history' ? 'primary' : ''} onClick={() => setTab('history')}>
            Decision History
          </button>
          <button className={tab === 'changed' ? 'primary' : ''} onClick={() => setTab('changed')}>
            What Changed
          </button>
        </div>
      </div>

      {localError && (
        <div role="alert" className="error">
          {localError}
        </div>
      )}

      <Load error={error} data={runs}>
        {!runs?.length ? (
          <Empty>No reconciliation assessments recorded yet for this site.</Empty>
        ) : tab === 'history' ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Invoice / Run</th>
                    <th>Integrity</th>
                    <th>Rule Set</th>
                    <th className="numeric">Invoiced</th>
                    <th className="numeric">Supported</th>
                    <th className="numeric">Unverified</th>
                    <th className="numeric">Variance</th>
                    <th className="numeric">Approved</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r: Row) => (
                    <tr key={r.run_id}>
                      <td>
                        <button className="link-button" onClick={() => openRun(r.run_id)}>
                          {r.supplier_invoice_no || r.invoice_id}
                        </button>
                        <small>
                          {r.is_current ? 'Current · ' : 'Historical · '}
                          {r.created_at ? new Date(r.created_at).toLocaleString() : r.run_id}
                        </small>
                      </td>
                      <td>
                        <Badge>{r.snapshot_integrity}</Badge>
                      </td>
                      <td>{r.rule_set_version}</td>
                      <td className="numeric">{money(r.invoiced_amount, r.currency)}</td>
                      <td className="numeric">{money(r.supported_amount, r.currency)}</td>
                      <td className="numeric">{money(r.unverified_amount, r.currency)}</td>
                      <td className="numeric">{money(r.quantified_variance, r.currency)}</td>
                      <td className="numeric">{money(r.approved_amount, r.currency)}</td>
                      <td className="actions">
                        <button onClick={() => openRun(r.run_id)}>Reconstruct</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {detail && (
              <div style={{ marginTop: '1.5rem' }}>
                <div className="panel-heading">
                  <div>
                    <h3>
                      Snapshot Reconstruction — {detail.supplier_invoice_no} (
                      {detail.run_id.slice(0, 8)})
                    </h3>
                    <p>
                      Integrity: <strong>{detail.snapshot_integrity}</strong> · Hash:{' '}
                      <code>{String(detail.snapshot_hash || '').slice(0, 16)}…</code>
                    </p>
                  </div>
                  <div className="button-group">
                    <button
                      onClick={() =>
                        download(
                          `/decision-history/${selectedRun}/report?format=json`,
                          p.token,
                          `decision-history-${selectedRun}.json`
                        )
                      }
                    >
                      Export JSON
                    </button>
                    <button
                      onClick={() =>
                        download(
                          `/decision-history/${selectedRun}/report?format=html`,
                          p.token,
                          `decision-history-${selectedRun}.html`
                        )
                      }
                    >
                      Export HTML Report
                    </button>
                  </div>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Reference / Work Code</th>
                        <th>Evidence Status</th>
                        <th className="numeric">Invoiced</th>
                        <th className="numeric">Supported</th>
                        <th className="numeric">Unverified</th>
                        <th className="numeric">Variance</th>
                        <th className="numeric">Approved</th>
                        <th>Findings</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(detail.lines || []).map((line: Row) => (
                        <tr key={line.invoice_line_id}>
                          <td>
                            <strong>{line.work_reference || line.work_code}</strong>
                            <small>{line.description || 'Unclassified'}</small>
                          </td>
                          <td>
                            <Badge>{line.evidence_status}</Badge>
                          </td>
                          <td className="numeric">
                            {money(line.invoiced_amount, detail.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.supported_amount, detail.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.unverified_amount, detail.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.quantified_variance, detail.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.approved_amount, detail.currency)}
                          </td>
                          <td>
                            {(line.findings || []).map((f: Row) => f.rule_code).join(', ') ||
                              'None'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        ) : (
          <div>
            <div className="form-grid" style={{ marginBottom: '1rem' }}>
              <label>
                Previous assessment
                <select value={prevRun} onChange={(e) => setPrevRun(e.target.value)}>
                  <option value="">Select run…</option>
                  {runs.map((r: Row) => (
                    <option key={r.run_id} value={r.run_id}>
                      {r.supplier_invoice_no} · {r.is_current ? 'Current' : 'Historical'} ·{' '}
                      {money(r.supported_amount, r.currency)} supported ({r.run_id.slice(0, 8)})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Current assessment
                <select value={currRun} onChange={(e) => setCurrRun(e.target.value)}>
                  <option value="">Select run…</option>
                  {runs.map((r: Row) => (
                    <option key={r.run_id} value={r.run_id}>
                      {r.supplier_invoice_no} · {r.is_current ? 'Current' : 'Historical'} ·{' '}
                      {money(r.supported_amount, r.currency)} supported ({r.run_id.slice(0, 8)})
                    </option>
                  ))}
                </select>
              </label>
              <button className="primary" onClick={runCompare} disabled={!prevRun || !currRun}>
                Compare assessments
              </button>
            </div>

            {comparison && (
              <>
                <div className="metric-grid" style={{ marginBottom: '1rem' }}>
                  <div className="metric">
                    <span>Changed lines</span>
                    <strong>{comparison.changed_lines_count}</strong>
                  </div>
                  <div className="metric">
                    <span>Unchanged lines</span>
                    <strong>{comparison.unchanged_lines_count}</strong>
                  </div>
                  <div className="metric">
                    <span>Supported delta</span>
                    <strong>{money(comparison.delta_totals.supported, comparison.currency)}</strong>
                  </div>
                  <div className="metric">
                    <span>Unverified delta</span>
                    <strong>
                      {money(comparison.delta_totals.unverified, comparison.currency)}
                    </strong>
                  </div>
                  <div className="metric">
                    <span>Variance delta</span>
                    <strong>
                      {money(comparison.delta_totals.quantified_variance, comparison.currency)}
                    </strong>
                  </div>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Line</th>
                        <th>Status</th>
                        <th className="numeric">Prev Supported</th>
                        <th className="numeric">Curr Supported</th>
                        <th className="numeric">Delta Supported</th>
                        <th className="numeric">Delta Unverified</th>
                        <th>Explanation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(comparison.lines || []).map((line: Row) => (
                        <tr key={line.invoice_line_id}>
                          <td>
                            <strong>{line.work_reference || line.work_code}</strong>
                          </td>
                          <td>
                            <Badge>{line.financially_changed ? 'changed' : 'unchanged'}</Badge>
                          </td>
                          <td className="numeric">
                            {money(line.previous.supported, comparison.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.current.supported, comparison.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.delta.supported, comparison.currency)}
                          </td>
                          <td className="numeric">
                            {money(line.delta.unverified, comparison.currency)}
                          </td>
                          <td>
                            {line.explanation}
                            {line.attribution_ambiguous && (
                              <small> · Attribution ambiguous — review manually</small>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        )}
      </Load>
    </section>
  )
}
