import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api, money } from './api'
import type { Row } from './api'
import { UnitSelect } from './components/UnitSelect'

type Props = {
  contract: Row
  token: string
  revision: number
  busy: boolean
  can: (...roles: string[]) => boolean
  act: (fn: () => Promise<unknown>, message?: string) => Promise<void>
}

export function ContractVersions(p: Props) {
  const [versions, setVersions] = useState<Row[]>([])
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    let active = true
    api(`/contracts/${p.contract.id}/versions`, p.token)
      .then((data) => {
        if (active) {
          setVersions(data)
          setError('')
        }
      })
      .catch((e) => {
        if (active) setError(e.message)
      })
    return () => {
      active = false
    }
  }, [open, p.contract.id, p.token, p.revision])

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const values: Record<string, string> = {}
    for (const [key, value] of new FormData(form)) {
      if (typeof value === 'string' && value !== '') values[key] = value
    }
    p.act(async () => {
      await api(`/contracts/${p.contract.id}/versions`, p.token, values)
      form.reset()
    }, 'Contract revision drafted for independent approval.')
  }

  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Versions &amp; revisions</summary>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {versions.map((v) => (
        <div key={v.id} className="version-record">
          <strong>
            Version {v.version_no} · {v.lifecycle_status || v.status}
          </strong>
          <p>
            {String(v.effective_from).slice(0, 10)} —{' '}
            {v.effective_to ? String(v.effective_to).slice(0, 10) : 'Open ended'}
          </p>
          {v.rates.map((r: Row) => (
            <p key={r.work_code}>
              {r.work_code} · {money(r.rate)} / {r.unit}
              {r.cap_hours ? ` · Cap ${r.cap_hours} units per line` : ''}
              {r.minimum_explicit && r.minimum_hours
                ? ` · Explicit minimum ${r.minimum_hours} units`
                : ''}
              {r.standby_explicit && r.standby_rate
                ? ` · Standby rate ${money(r.standby_rate)}`
                : ''}
            </p>
          ))}
          <small className="mono">
            {v.content_hash ? `SHA-256: ${v.content_hash}` : 'Draft terms'}
            {v.approved_by ? ` · Approver ${v.approved_by}` : ''}
          </small>
        </div>
      ))}
      {p.can('contract_preparer', 'tenant_admin') && p.contract.status !== 'draft' && (
        <form onSubmit={submit} className="revision-form">
          <label className="field">
            <span>Revision effective from</span>
            <input name="effective_from" type="date" required />
          </label>
          <label className="field">
            <span>Revised rate (USD per unit)</span>
            <input name="rate" type="number" min="0" step="0.01" required />
          </label>
          <label className="field">
            <span>Revision work code</span>
            <input name="work_code" defaultValue={p.contract.work_code || 'EQ-HIRE'} required />
          </label>
          <label className="field">
            <span>Revision unit</span>
            <UnitSelect />
          </label>
          <label className="field">
            <span>Cap quantity optional</span>
            <input name="cap_hours" type="number" min="0.01" step="0.01" />
          </label>
          <label className="field">
            <span>Minimum quantity optional</span>
            <input name="minimum_hours" type="number" min="0.01" step="0.01" />
          </label>
          <label className="field">
            <span>Apply explicit minimum</span>
            <input name="minimum_explicit" type="checkbox" value="true" />
          </label>
          <label className="field">
            <span>Tax treatment</span>
            <select name="tax_treatment" defaultValue="none">
              <option value="none">No tax decomposition</option>
              <option value="inclusive">Inclusive</option>
              <option value="exclusive">Exclusive</option>
            </select>
          </label>
          <label className="field">
            <span>Tax rate percent</span>
            <input name="tax_rate_percent" type="number" min="0" step="0.01" defaultValue="0" />
          </label>
          <button disabled={p.busy}>Draft revision</button>
          <p className="muted small">
            Existing approved versions and historical assessments remain recorded. The latest
            approved effective date determines the applicable terms.
          </p>
        </form>
      )}
    </details>
  )
}
