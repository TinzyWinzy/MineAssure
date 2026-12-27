import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, download, money } from '../api'
import type { Row } from '../api'
import type { Props } from '../hooks'
import { useRemote } from '../useRemote'
import { Badge, Empty, Load } from '../views'

type Tab = 'contractors' | 'exploration' | 'scenarios' | 'value' | 'reports' | 'interop'

export function Intelligence(p: Props) {
  const [tab, setTab] = useState<Tab>('contractors')
  const { data: contractors, error: cErr } = useRemote(
    `/intelligence/contractors?${p.query}`,
    p.token,
    p.revision
  )
  const { data: exploration, error: eErr } = useRemote(
    `/exploration/summary?${p.query}`,
    p.token,
    p.revision
  )
  const { data: runs } = useRemote(`/decision-history?${p.query}`, p.token, p.revision)
  const { data: valueSummary, error: vErr } = useRemote(
    `/value-outcomes/summary?${p.query}`,
    p.token,
    p.revision
  )
  const { data: reports, error: rErr } = useRemote(`/ic-reports?${p.query}`, p.token, p.revision)
  const { data: entitlements } = useRemote(
    `/entitlements?org_id=${encodeURIComponent(p.scope.org_id)}`,
    p.token,
    p.revision
  )
  const { data: sandbox } = useRemote('/integrations/sandbox-payloads', p.token, p.revision)

  const [simRunId, setSimRunId] = useState('')
  const [simDeltaQty, setSimDeltaQty] = useState('0')
  const [simWithdraw, setSimWithdraw] = useState(false)
  const [simResult, setSimResult] = useState<Row | null>(null)
  const [simError, setSimError] = useState('')

  async function runSimulation(e: FormEvent) {
    e.preventDefault()
    if (!simRunId) return
    setSimError('')
    try {
      const detail = await api(`/decision-history/${simRunId}`, p.token)
      const firstLine = detail.lines?.[0]
      const overrides = firstLine
        ? [
            {
              invoice_line_id: firstLine.invoice_line_id,
              additional_verified_qty: simDeltaQty || '0',
              withdraw_evidence: simWithdraw,
            },
          ]
        : []
      const res = await api('/scenarios/simulate', p.token, {
        ...p.scope,
        run_id: simRunId,
        name: simWithdraw ? 'Withdraw evidence scenario' : `Verify +${simDeltaQty} units scenario`,
        overrides,
      })
      setSimResult(res)
    } catch (err) {
      setSimError((err as Error).message)
    }
  }

  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>Intelligence &amp; Assurance Planning</h2>
          <p>
            Contractor metrics, exploration cost traceability, read-only what-if analysis, verified
            financial value, Investment Committee packs, and interoperability readiness.
          </p>
        </div>
        <div className="button-group" style={{ flexWrap: 'wrap' }}>
          {(
            [
              ['contractors', 'Contractors'],
              ['exploration', 'Exploration'],
              ['scenarios', 'What-If'],
              ['value', 'Verified Value'],
              ['reports', 'IC Reports'],
              ['interop', 'Interop & Licence'],
            ] as [Tab, string][]
          ).map(([id, label]) => (
            <button key={id} className={tab === id ? 'primary' : ''} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {tab === 'contractors' && (
        <Load error={cErr} data={contractors}>
          {!contractors?.length ? (
            <Empty>No contractor performance records available yet.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Contractor</th>
                    <th>Status</th>
                    <th className="numeric">Submitted</th>
                    <th className="numeric">Supported</th>
                    <th className="numeric">Completeness</th>
                    <th className="numeric">Accuracy</th>
                    <th className="numeric">Exceptions</th>
                  </tr>
                </thead>
                <tbody>
                  {contractors.map((c: Row) => (
                    <tr key={c.contractor_id}>
                      <td>{c.contractor_name}</td>
                      <td>
                        <Badge>{c.status_label}</Badge>
                      </td>
                      <td className="numeric">{money(c.submitted_amount, c.currency)}</td>
                      <td className="numeric">{money(c.supported_amount, c.currency)}</td>
                      <td className="numeric">{c.evidence_completeness_pct}%</td>
                      <td className="numeric">{c.invoice_accuracy_pct}%</td>
                      <td className="numeric">{c.total_exceptions}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="note">{contractors[0]?.limitations}</p>
            </div>
          )}
        </Load>
      )}

      {tab === 'exploration' && (
        <Load error={eErr} data={exploration}>
          {!exploration?.programmes?.length ? (
            <Empty>
              No exploration programmes registered yet. Load the SA benchmark from Overview or
              register a programme via API.
            </Empty>
          ) : (
            <>
              <h3>Programmes</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Code / Tenement</th>
                      <th>Name</th>
                      <th className="numeric">Holes</th>
                      <th className="numeric">Max Depth (m)</th>
                      <th className="numeric">Budget</th>
                      <th className="numeric">Supported</th>
                      <th className="numeric">Remaining</th>
                      <th className="numeric">Cost / m</th>
                    </tr>
                  </thead>
                  <tbody>
                    {exploration.programmes.map((pr: Row) => (
                      <tr key={pr.id}>
                        <td>
                          <strong>{pr.code}</strong>
                          <small>{pr.tenement || '—'}</small>
                        </td>
                        <td>{pr.name}</td>
                        <td className="numeric">{pr.drillhole_count}</td>
                        <td className="numeric">{pr.recorded_max_depth_total_m}</td>
                        <td className="numeric">
                          {pr.budget_amount ? money(pr.budget_amount, pr.currency) : '—'}
                        </td>
                        <td className="numeric">{money(pr.supported_amount, pr.currency)}</td>
                        <td className="numeric">
                          {pr.remaining_budget ? money(pr.remaining_budget, pr.currency) : '—'}
                        </td>
                        <td className="numeric">
                          {pr.supported_cost_per_metre
                            ? money(pr.supported_cost_per_metre, pr.currency)
                            : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {exploration.drillholes?.length > 0 && (
                <>
                  <h3 style={{ marginTop: '1rem' }}>Drillholes</h3>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Hole ID</th>
                          <th>Target</th>
                          <th className="numeric">Planned (m)</th>
                          <th className="numeric">Max Depth (m)</th>
                          <th className="numeric">Actual (m)</th>
                          <th className="numeric">Accepted (m)</th>
                          <th className="numeric">Supported</th>
                        </tr>
                      </thead>
                      <tbody>
                        {exploration.drillholes.map((h: Row) => (
                          <tr key={h.id}>
                            <td>{h.hole_id}</td>
                            <td>{h.target_name || '—'}</td>
                            <td className="numeric">{h.planned_depth_m ?? '—'}</td>
                            <td className="numeric">{h.recorded_max_depth_m ?? '—'}</td>
                            <td className="numeric">{h.actual_drilled_m ?? '—'}</td>
                            <td className="numeric">{h.accepted_m ?? '—'}</td>
                            <td className="numeric">{money(h.supported_amount)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
              <p className="note">{exploration.caveat}</p>
            </>
          )}
        </Load>
      )}

      {tab === 'scenarios' && (
        <div>
          <p className="note" style={{ fontWeight: 600 }}>
            Scenario analysis — not an approved financial decision. Simulations never modify live
            evidence, history, or approvals.
          </p>
          <form className="form-grid" onSubmit={runSimulation}>
            <label>
              Assessment run
              <select value={simRunId} onChange={(e) => setSimRunId(e.target.value)}>
                <option value="">Select run…</option>
                {(runs || []).map((r: Row) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.supplier_invoice_no} ({r.run_id.slice(0, 8)})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Additional verified quantity (line 1)
              <input
                type="number"
                step="0.01"
                value={simDeltaQty}
                onChange={(e) => setSimDeltaQty(e.target.value)}
              />
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <input
                type="checkbox"
                checked={simWithdraw}
                onChange={(e) => setSimWithdraw(e.target.checked)}
              />
              Simulate withdrawing evidence (line 1)
            </label>
            <button className="primary" type="submit" disabled={!simRunId}>
              Run simulation
            </button>
          </form>
          {simError && (
            <div role="alert" className="error">
              {simError}
            </div>
          )}
          {simResult && (
            <div style={{ marginTop: '1rem' }}>
              <div role="status" className="notice">
                {simResult.watermark}
              </div>
              <div className="metric-grid">
                <div className="metric">
                  <span>Actual supported</span>
                  <strong>{money(simResult.actual_totals.supported, simResult.currency)}</strong>
                </div>
                <div className="metric">
                  <span>Simulated supported</span>
                  <strong>{money(simResult.simulated_totals.supported, simResult.currency)}</strong>
                </div>
                <div className="metric">
                  <span>Delta supported</span>
                  <strong>{money(simResult.delta.supported, simResult.currency)}</strong>
                </div>
                <div className="metric">
                  <span>Delta unverified</span>
                  <strong>{money(simResult.delta.unverified, simResult.currency)}</strong>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'value' && (
        <Load error={vErr} data={valueSummary}>
          <p className="note">{valueSummary?.limitation}</p>
          <p>
            <code>{valueSummary?.formula}</code>
          </p>
          {!valueSummary?.outcomes?.length ? (
            <Empty>No finance-confirmed value outcomes recorded yet.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Status</th>
                    <th className="numeric">Amount</th>
                    <th>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {valueSummary.outcomes.map((o: Row) => (
                    <tr key={o.id}>
                      <td>{o.category}</td>
                      <td>
                        <Badge>{o.status}</Badge>
                      </td>
                      <td className="numeric">{money(o.amount, o.currency)}</td>
                      <td>{o.evidence_notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Load>
      )}

      {tab === 'reports' && (
        <Load error={rErr} data={reports}>
          <div style={{ marginBottom: '1rem' }}>
            <button
              className="primary"
              disabled={p.busy}
              onClick={() =>
                p.act(
                  () =>
                    api('/ic-reports', p.token, {
                      ...p.scope,
                      title: `IC Assurance Pack — ${new Date().toISOString().slice(0, 10)}`,
                      currency: 'USD',
                    }),
                  'Investment Committee report snapshot frozen.'
                )
              }
            >
              Freeze IC Report Snapshot
            </button>
          </div>
          {!reports?.length ? (
            <Empty>No frozen Investment Committee reports yet.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Frozen</th>
                    <th>Currency</th>
                    <th>SHA-256</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {reports.map((r: Row) => (
                    <tr key={r.id}>
                      <td>{r.title}</td>
                      <td>{r.frozen_at ? new Date(r.frozen_at).toLocaleString() : '—'}</td>
                      <td>{r.currency}</td>
                      <td>
                        <code>{String(r.content_hash).slice(0, 14)}…</code>
                      </td>
                      <td className="actions">
                        <button
                          onClick={() =>
                            download(
                              `/ic-reports/${r.id}/export?format=html`,
                              p.token,
                              `ic-${r.id}.html`
                            )
                          }
                        >
                          HTML
                        </button>
                        <button
                          onClick={() =>
                            download(
                              `/ic-reports/${r.id}/export?format=json`,
                              p.token,
                              `ic-${r.id}.json`
                            )
                          }
                        >
                          JSON
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Load>
      )}

      {tab === 'interop' && (
        <div>
          <h3>Licensing Entitlements</h3>
          {entitlements && (
            <div className="metric-grid" style={{ marginBottom: '1rem' }}>
              <div className="metric">
                <span>Support tier</span>
                <strong>{entitlements.support_tier}</strong>
              </div>
              <div className="metric">
                <span>Access mode</span>
                <strong>{entitlements.access_mode}</strong>
              </div>
              <div className="metric">
                <span>IP owner</span>
                <strong>{entitlements.ip_owner}</strong>
              </div>
              <div className="metric">
                <span>Evaluation only</span>
                <strong>{entitlements.evaluation_only ? 'Yes' : 'No'}</strong>
              </div>
            </div>
          )}
          <p className="note">{entitlements?.data_retention_policy}</p>
          <h3 style={{ marginTop: '1rem' }}>Vendor-Neutral Sandbox Payloads</h3>
          <p className="note">{sandbox?.disclaimer}</p>
          <pre style={{ overflowX: 'auto', fontSize: '12px' }}>
            {JSON.stringify(sandbox?.examples || {}, null, 2)}
          </pre>
        </div>
      )}
    </section>
  )
}
