import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, download, minorToMajor, money } from '../api'
import type { Row } from '../api'
import { AuditTable, InvoiceTable } from '../components/Tables'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Field, Load } from '../views'
import { ContractVersions } from '../ContractVersions'
import { FileCenter } from '../FileCenter'
import { RecordPanel } from '../RecordPanel'
import { WorkPackages } from './WorkPackages'
import { UnitSelect } from '../components/UnitSelect'
import { evidenceCategories, unitLabel } from '../units'

export function Resource(p: Props & { page: string; open: (id: string) => void }) {
  const paths: Record<string, string> = {
    Contractors: 'contractors',
    Contracts: 'contracts',
    Evidence: 'evidence',
    Invoices: 'invoices',
    Exceptions: 'cases',
    Approvals: 'approvals',
    Exports: 'exports',
    Audit: 'audit',
  }
  const { data, error } = useData(`/${paths[p.page]}?${p.query}`, p.token, p.revision)
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [form, setForm] = useState(false)
  const [record, setRecord] = useState<string | null>(null)
  const rows: Row[] = Array.isArray(data) ? data : data?.items || []
  const filtered = rows.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase())
  )
  const shown = filtered.slice(offset, offset + 12)
  const createAllowed =
    (p.page === 'Contracts' && p.can('contract_preparer', 'tenant_admin')) ||
    (p.page === 'Evidence' && p.can('operations_verifier', 'tenant_admin')) ||
    (p.page === 'Invoices' && p.can('ap_analyst', 'tenant_admin')) ||
    (p.page === 'Contractors' && p.can('tenant_admin'))
  const headers =
    p.page === 'Contractors'
      ? ['Contractor', 'Reference']
      : p.page === 'Contracts'
        ? ['Contract / Version', 'Effective from', 'Rate', 'Status', 'Action']
        : p.page === 'Evidence'
          ? ['Work reference', 'Service date', 'Quantity', 'Status', 'Action']
          : p.page === 'Exceptions'
            ? ['Finding / Case', 'Status', 'Investigation']
            : p.page === 'Approvals'
              ? ['Invoice line', 'Decision', 'Amount', 'Reviewer']
              : ['Batch', 'Status', 'Approved total', 'Artifact']
  return (
    <>
      <div className="toolbar">
        <label className="search">
          <span aria-hidden="true">⌕</span>
          <input
            aria-label={`Search ${p.page.toLowerCase()}`}
            placeholder={`Search ${p.page.toLowerCase()}…`}
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setOffset(0)
            }}
          />
        </label>
        {createAllowed && (
          <button className="primary" onClick={() => setForm(!form)}>
            {form
              ? 'Close form'
              : `+ ${p.page === 'Evidence' ? 'Register work' : 'Add ' + p.page.toLowerCase().replace(/s$/, '')}`}
          </button>
        )}
      </div>
      {record && (
        <RecordPanel
          key={record}
          {...p}
          kind={paths[p.page]}
          id={record}
          close={() => setRecord(null)}
          openInvoice={p.open}
        />
      )}
      {form && <CreateForm {...p} close={() => setForm(false)} />}
      {['Evidence', 'Invoices'].includes(p.page) && createAllowed && (
        <details className="panel import-panel">
          <summary>Import CSV / XLSX with validation and outputs</summary>
          <FileCenter
            {...p}
            kind={p.page === 'Evidence' ? 'evidence' : 'invoice'}
            openInvoice={p.open}
          />
        </details>
      )}
      <Load error={error} data={data}>
        <section className="panel">
          <div className="panel-heading">
            <h2>
              {p.page === 'Approvals'
                ? 'Decision history'
                : p.page === 'Exceptions'
                  ? 'Investigation queue'
                  : p.page}
            </h2>
            <span className="count">{filtered.length} records</span>
          </div>
          {p.page === 'Invoices' ? (
            <InvoiceTable rows={shown} open={p.open} manage={setRecord} />
          ) : p.page === 'Audit' ? (
            <AuditTable rows={shown} />
          ) : !shown.length ? (
            <Empty>
              {p.page === 'Approvals'
                ? 'Open an assessed invoice to record a finance decision.'
                : p.page === 'Exports'
                  ? 'Create an approved-cost export from an invoice after finance approval.'
                  : 'No matching records in this site.'}
            </Empty>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable records">
              <table>
                <thead>
                  <tr>
                    {headers.map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.id}>
                      {p.page === 'Contractors' ? (
                        <>
                          <td>
                            {r.name}
                            <button className="record-action" onClick={() => setRecord(r.id)}>
                              Details &amp; edit
                            </button>
                          </td>
                          <td className="mono">{r.id}</td>
                        </>
                      ) : p.page === 'Contracts' ? (
                        <>
                          <td>
                            {r.title}
                            <small>
                              {r.work_code || 'EQ-HIRE'} · Version {r.version_no || 1}
                            </small>
                            <ContractVersions {...p} contract={r} />
                            <button className="record-action" onClick={() => setRecord(r.id)}>
                              Details &amp; edit
                            </button>
                          </td>
                          <td>{String(r.effective_from || '').slice(0, 10)}</td>
                          <td>
                            {money(r.rate)} / {unitLabel(r.unit, 1)}
                          </td>
                          <td>
                            <Badge>{r.lifecycle_status || r.status}</Badge>
                          </td>
                          <td>
                            {r.status === 'draft' && p.can('contract_approver') ? (
                              <button
                                disabled={p.busy}
                                onClick={() =>
                                  p.act(
                                    () =>
                                      api(
                                        `/contracts/${r.id}/approve?version_id=${encodeURIComponent(r.version_id)}`,
                                        p.token,
                                        {}
                                      ),
                                    'Contract approved.'
                                  )
                                }
                              >
                                Approve terms
                              </button>
                            ) : (
                              <span className="muted">
                                {r.status === 'approved'
                                  ? 'Immutable terms'
                                  : 'Distinct approver required'}
                              </span>
                            )}
                          </td>
                        </>
                      ) : p.page === 'Evidence' ? (
                        <>
                          <td>
                            {r.work_reference || r.id}
                            <small>
                              {r.work_code}
                              {r.location_ref ? ` · ${r.location_ref}` : ''}
                              {r.evidence_quality
                                ? ` · ${String(r.evidence_quality).replaceAll('_', ' ')}`
                                : ''}
                            </small>
                            <button className="record-action" onClick={() => setRecord(r.id)}>
                              Details &amp; edit
                            </button>
                          </td>
                          <td>{String(r.service_date).slice(0, 10)}</td>
                          <td>
                            {r.quantity} {r.unit || ''}
                          </td>
                          <td>
                            <Badge>{r.status}</Badge>
                          </td>
                          <td>
                            {r.status === 'imported' && p.can('operations_verifier') ? (
                              <button
                                disabled={p.busy}
                                onClick={() =>
                                  p.act(
                                    () => api(`/evidence/${r.id}/attest`, p.token, {}),
                                    'Work evidence attested.'
                                  )
                                }
                              >
                                Attest record
                              </button>
                            ) : (
                              <span className="muted">
                                {r.status === 'attested'
                                  ? 'Verified by operations'
                                  : 'Independent verifier required'}
                              </span>
                            )}
                          </td>
                        </>
                      ) : p.page === 'Exceptions' ? (
                        <>
                          <td>
                            <strong>{r.rule_code || 'Investigation'}</strong>
                            <small>{r.message || r.finding_id}</small>
                          </td>
                          <td>
                            <Badge>{r.status}</Badge>
                          </td>
                          <td>
                            <CommentForm {...p} id={r.id} />
                          </td>
                        </>
                      ) : p.page === 'Approvals' ? (
                        <>
                          <td className="mono">{r.invoice_line_id}</td>
                          <td>
                            <Badge>{r.decision}</Badge>
                            <small>{r.reason}</small>
                          </td>
                          <td>{money(r.amount)}</td>
                          <td>{r.approver_email || r.approver_id}</td>
                        </>
                      ) : (
                        <>
                          <td className="mono">
                            {r.id}
                            <small>SHA-256: {String(r.artifact_hash || '').slice(0, 18)}…</small>
                          </td>
                          <td>
                            <Badge>{r.status}</Badge>
                          </td>
                          <td>{money(minorToMajor(r.total_minor, r.currency), r.currency)}</td>
                          <td>
                            <button
                              onClick={() =>
                                p.act(
                                  () =>
                                    download(
                                      `/exports/${r.id}/download`,
                                      p.token,
                                      `mineassure-${r.id}.csv`
                                    ),
                                  'Approved-cost snapshot downloaded.'
                                )
                              }
                            >
                              Download CSV ↗
                            </button>
                          </td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="pagination">
            <span>
              {filtered.length ? `${offset + 1}–${Math.min(offset + 12, filtered.length)}` : '0'} of{' '}
              {filtered.length}
            </span>
            <div>
              <button disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 12))}>
                Previous
              </button>
              <button
                disabled={offset + 12 >= filtered.length}
                onClick={() => setOffset(offset + 12)}
              >
                Next
              </button>
            </div>
          </div>
        </section>
      </Load>
      {p.page === 'Contracts' && <WorkPackages {...p} />}
    </>
  )
}

function CommentForm(p: Props & { id: string }) {
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const f = e.currentTarget
        const text = new FormData(f).get('body')
        p.act(
          () => api(`/cases/${p.id}/comments`, p.token, { body: text }),
          'Investigation comment saved.'
        ).then(() => f.reset())
      }}
    >
      <input
        aria-label="Investigation comment"
        name="body"
        required
        placeholder="Record investigation note…"
        maxLength={4000}
      />
      <button disabled={p.busy || !p.can('ap_analyst', 'finance_approver')}>Add note</button>
    </form>
  )
}

function CreateForm(p: Props & { page: string; close: () => void }) {
  const { data: contracts } = useData(`/contracts?${p.query}`, p.token, p.revision)
  const { data: contractors } = useData(`/contractors?${p.query}`, p.token, p.revision)
  const { data: workPackages } = useData(`/work-packages?${p.query}`, p.token, p.revision)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget))
    const path = p.page === 'Evidence' ? 'evidence' : p.page.toLowerCase()
    const body: Row = { ...p.scope, ...f }
    if (p.page === 'Evidence' || p.page === 'Contracts') {
      for (const [key, value] of Object.entries(body)) {
        if (value === '') delete body[key]
      }
    }
    if (p.page === 'Invoices') {
      body.lines = [
        {
          work_code: f.work_code,
          service_date: f.service_date,
          quantity: f.quantity,
          unit_price: f.unit_price,
          work_reference: f.work_reference,
          unit: f.unit,
        },
      ]
      for (const k of [
        'work_code',
        'service_date',
        'quantity',
        'unit_price',
        'work_reference',
        'unit',
      ])
        delete body[k]
    }
    await p.act(async () => {
      await api(`/${path}`, p.token, body)
      p.close()
    }, 'Record registered. Independent approval or attestation may be required.')
  }
  return (
    <section className="panel form-panel">
      <h2>
        {p.page === 'Evidence'
          ? 'Register independent work'
          : `New ${p.page.toLowerCase().replace(/s$/, '')}`}
      </h2>
      <form onSubmit={submit}>
        <div className="form-grid">
          {p.page === 'Contractors' ? (
            <Field label="Contractor name">
              <input name="name" required maxLength={150} />
            </Field>
          ) : (
            <>
              {p.page === 'Contracts' ? (
                <>
                  <Field label="Contract title">
                    <input name="title" required />
                  </Field>
                  <Field label="Contractor">
                    <select name="contractor_id" required>
                      {(contractors || []).map((c: Row) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Effective from">
                    <input name="effective_from" type="date" defaultValue="2026-10-01" required />
                  </Field>
                  <Field label="Rate (USD per unit)">
                    <input
                      name="rate"
                      type="number"
                      min="0.01"
                      step="0.01"
                      defaultValue="240"
                      required
                    />
                  </Field>
                  <Field label="Rate unit">
                    <UnitSelect />
                  </Field>
                  <Field label="Cap quantity optional">
                    <input name="cap_hours" type="number" min="0.01" step="0.01" />
                  </Field>
                  <Field label="Minimum quantity optional">
                    <input name="minimum_hours" type="number" min="0.01" step="0.01" />
                  </Field>
                  <Field label="Apply explicit minimum">
                    <input name="minimum_explicit" type="checkbox" value="true" />
                  </Field>
                  <Field label="Tax treatment">
                    <select name="tax_treatment" defaultValue="none">
                      <option value="none">No tax decomposition</option>
                      <option value="inclusive">Inclusive</option>
                      <option value="exclusive">Exclusive</option>
                    </select>
                  </Field>
                  <Field label="Tax rate percent">
                    <input
                      name="tax_rate_percent"
                      type="number"
                      min="0"
                      step="0.01"
                      defaultValue="0"
                    />
                  </Field>
                </>
              ) : (
                <>
                  <Field label="Contract">
                    <select name="contract_id" required>
                      {(contracts || []).map((c: Row) => (
                        <option key={c.id} value={c.id}>
                          {c.title}
                        </option>
                      ))}
                    </select>
                  </Field>
                  {p.page === 'Invoices' && (
                    <Field label="Supplier invoice number">
                      <input name="supplier_invoice_no" required placeholder="INV-2026-004" />
                    </Field>
                  )}
                  <Field label="Service date">
                    <input name="service_date" type="date" defaultValue="2026-10-10" required />
                  </Field>
                  <Field label="Work reference">
                    <input name="work_reference" required placeholder="SHIFT-004" />
                  </Field>
                  <Field label="Quantity">
                    <input name="quantity" type="number" min="0.01" step="0.01" required />
                  </Field>
                  <Field label="Unit of measure">
                    <UnitSelect />
                  </Field>
                  {p.page === 'Invoices' && (
                    <Field label="Billed rate (USD per unit)">
                      <input
                        name="unit_price"
                        type="number"
                        min="0.01"
                        step="0.01"
                        defaultValue="240"
                        required
                      />
                    </Field>
                  )}
                </>
              )}
              <Field label="Work code">
                <input name="work_code" defaultValue="EQ-HIRE" required />
              </Field>
              {p.page === 'Evidence' && (
                <>
                  <Field label="Work package optional">
                    <select name="work_package_id" defaultValue="">
                      <option value="">No package link</option>
                      {(Array.isArray(workPackages) ? workPackages : []).map((pkg: Row) => (
                        <option key={pkg.id} value={pkg.id}>
                          {pkg.code} · {pkg.name} · planned {pkg.planned_quantity} {pkg.unit}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Location ref">
                    <input name="location_ref" maxLength={200} placeholder="Pad, hole or area" />
                  </Field>
                  <Field label="Equipment ref">
                    <input name="equipment_ref" maxLength={200} placeholder="Rig or machine" />
                  </Field>
                  <Field label="Operator ref">
                    <input name="operator_ref" maxLength={200} />
                  </Field>
                  <Field label="Source type">
                    <select name="source_type" defaultValue="contractor_reported">
                      <option value="contractor_reported">Contractor reported</option>
                      <option value="system_derived">System derived</option>
                      <option value="estimated">Estimated</option>
                      <option value="disputed">Disputed</option>
                    </select>
                  </Field>
                  <Field label="Evidence category">
                    <select name="evidence_category" defaultValue="operational_record">
                      {evidenceCategories.map((category) => (
                        <option key={category} value={category}>
                          {category.replaceAll('_', ' ')}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Source system">
                    <input
                      name="source_system"
                      maxLength={200}
                      placeholder="Dispatch or log system"
                    />
                  </Field>
                  <Field label="GPS latitude">
                    <input name="gps_latitude" type="number" step="0.0000001" min="-90" max="90" />
                  </Field>
                  <Field label="GPS longitude">
                    <input
                      name="gps_longitude"
                      type="number"
                      step="0.0000001"
                      min="-180"
                      max="180"
                    />
                  </Field>
                  <Field label="Field notes">
                    <input name="notes" maxLength={4000} />
                  </Field>
                </>
              )}
            </>
          )}
        </div>
        <div className="form-actions">
          <p className="muted small">
            {p.page === 'Evidence'
              ? 'A different operations verifier must attest this independent source before reconciliation.'
              : 'Records are scoped to the selected mine site.'}
          </p>
          <button type="submit" className="primary" disabled={p.busy}>
            Save record
          </button>
        </div>
      </form>
    </section>
  )
}
