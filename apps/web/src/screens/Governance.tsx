import { useState } from 'react'
import { api, base, download, money } from '../api'
import type { Row } from '../api'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Field, Load } from '../views'

const CHANGE_NEXT: Record<string, string[]> = {
  draft: ['submitted', 'withdrawn'],
  submitted: ['completeness_check', 'withdrawn'],
  completeness_check: ['technical_commercial_review', 'clarification_required', 'withdrawn'],
  technical_commercial_review: ['clarification_required', 'approval_pending', 'withdrawn'],
  clarification_required: ['technical_commercial_review', 'withdrawn'],
  approval_pending: ['approved', 'rejected', 'withdrawn'],
  approved: ['implemented', 'withdrawn'],
  implemented: ['verified_closed'],
  rejected: [],
  withdrawn: [],
  verified_closed: [],
}

const CLARIFICATION_NEXT: Record<string, string[]> = {
  draft: ['submitted', 'withdrawn'],
  submitted: ['assigned', 'withdrawn'],
  assigned: ['response_received', 'escalated', 'withdrawn'],
  response_received: ['under_review', 'escalated', 'withdrawn'],
  under_review: ['assigned', 'resolved', 'escalated', 'withdrawn'],
  escalated: ['assigned', 'resolved', 'closed', 'withdrawn'],
  resolved: ['closed', 'withdrawn'],
  closed: [],
  withdrawn: [],
}

function formValues(form: HTMLFormElement) {
  const values: Record<string, string> = {}
  for (const [key, value] of new FormData(form)) {
    if (typeof value === 'string' && value !== '') values[key] = value
  }
  return values
}

function asRows(data: unknown): Row[] {
  return Array.isArray(data) ? data : []
}

function UserSelect({
  label,
  name,
  users,
  required = false,
}: {
  label: string
  name: string
  users: Row[]
  required?: boolean
}) {
  return (
    <Field label={label}>
      <select name={name} required={required} defaultValue="">
        <option value="">Select a user in this site</option>
        {users.map((user) => (
          <option key={user.id} value={user.id}>
            {user.email} · {(user.roles || []).join(', ').replaceAll('_', ' ')}
          </option>
        ))}
      </select>
    </Field>
  )
}

export function Governance(p: Props) {
  const [changeSearch, setChangeSearch] = useState('')
  const [clarificationSearch, setClarificationSearch] = useState('')
  const contractsData = useData(`/contracts?${p.query}`, p.token, p.revision)
  const usersData = useData(`/admin/users?${p.query}`, p.token, p.revision)
  const changesData = useData(
    `/change-requests?${p.query}${changeSearch ? `&q=${encodeURIComponent(changeSearch)}` : ''}`,
    p.token,
    p.revision
  )
  const clarificationsData = useData(
    `/clarification-requests?${p.query}${clarificationSearch ? `&q=${encodeURIComponent(clarificationSearch)}` : ''}`,
    p.token,
    p.revision
  )
  const instrumentsData = useData(`/statutory-instruments?${p.query}`, p.token, p.revision)
  const obligationsData = useData(`/regulatory-obligations?${p.query}`, p.token, p.revision)
  const contracts = asRows(contractsData.data)
  const users: Row[] = Array.from(
    new Map(
      asRows(usersData.data).map((user) => [
        user.id,
        {
          ...user,
          roles: Array.from(new Set([...(user.roles || []), ...(user.role ? [user.role] : [])])),
        },
      ])
    ).values()
  )
  const changes = asRows(changesData.data)
  const clarifications = asRows(clarificationsData.data)
  const instruments = asRows(instrumentsData.data)
  const obligations = asRows(obligationsData.data)
  const [selectedSI, setSelectedSI] = useState('')
  const contractTitle = (id: string) =>
    contracts.find((contract) => contract.id === id)?.title || id
  const canRequest = p.can('contract_preparer', 'operations_verifier', 'ap_analyst', 'tenant_admin')
  const canRegister = p.can('tenant_admin', 'contract_approver')

  return (
    <>
      <NotificationsPanel p={p} />
      <ApprovalPolicyPanel p={p} />
      <DeadlinesPanel p={p} users={users} />
      <ImpactTasksPanel p={p} users={users} />
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Governance export</h2>
            <p>
              Change, clarification, statutory, obligation and attachment metadata for this site.
            </p>
          </div>
          <div className="button-group">
            <button
              onClick={() =>
                p.act(
                  () =>
                    download(
                      `/governance/export?${p.query}&format=json`,
                      p.token,
                      'mineassure-governance-export.json'
                    ),
                  'Governance JSON export downloaded.'
                )
              }
            >
              Download JSON
            </button>
            <button
              onClick={() =>
                p.act(
                  () =>
                    download(
                      `/governance/export?${p.query}&format=csv`,
                      p.token,
                      'mineassure-governance-export.csv'
                    ),
                  'Governance CSV export downloaded.'
                )
              }
            >
              Download CSV
            </button>
          </div>
        </div>
        <p className="muted small">
          Attachment bytes are not included. Download each file through its authorised attachment
          record.
        </p>
      </section>
      {canRequest && <ChangeForm p={p} contracts={contracts} />}
      <Load error={changesData.error} data={changesData.data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Contract change requests</h2>
              <p>
                Drafts change nothing. Only an approved and implemented change creates a new
                contract version.
              </p>
            </div>
            <span className="count">{changes.length} records</span>
          </div>
          <label className="search">
            <span aria-hidden="true">⌕</span>
            <input
              aria-label="Search change requests"
              placeholder="Search changes…"
              value={changeSearch}
              onChange={(e) => setChangeSearch(e.target.value)}
            />
          </label>
          {!changes.length ? (
            <Empty>
              No change requests in this site. A proposed baseline change should start here.
            </Empty>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Change requests">
              <table>
                <thead>
                  <tr>
                    <th>Request</th>
                    <th>Contract</th>
                    <th>Status</th>
                    <th>Impact</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {changes.map((row) => (
                    <tr key={row.id}>
                      <td>
                        {row.title}
                        <small>{row.proposed_change}</small>
                      </td>
                      <td>{contractTitle(row.contract_id)}</td>
                      <td>
                        <Badge>{row.status}</Badge>
                        {row.resulting_version_id && (
                          <small>Version {row.resulting_version_id}</small>
                        )}
                      </td>
                      <td>
                        <small>
                          {row.cost_impact_amount
                            ? `${money(row.cost_impact_amount, row.cost_currency || 'USD')} `
                            : ''}
                          {row.affected_work_code || 'No rate line'}
                          {row.rate_delta ? ` · delta ${row.rate_delta}` : ''}
                        </small>
                      </td>
                      <td>
                        <ChangeAction p={p} row={row} users={users} />
                        <Attachments p={p} entityType="change_requests" entityId={row.id} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </Load>

      {canRequest && (
        <ClarificationForm
          p={p}
          contracts={contracts}
          changes={changes}
          instruments={instruments}
        />
      )}
      <Load error={clarificationsData.error} data={clarificationsData.data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Clarification requests</h2>
              <p>
                Questions and answers with a full history. A clarification never amends a contract
                by itself.
              </p>
            </div>
            <span className="count">{clarifications.length} records</span>
          </div>
          <label className="search">
            <span aria-hidden="true">⌕</span>
            <input
              aria-label="Search clarification requests"
              placeholder="Search clarifications…"
              value={clarificationSearch}
              onChange={(e) => setClarificationSearch(e.target.value)}
            />
          </label>
          {!clarifications.length ? (
            <Empty>
              No clarifications in this site. Raise ambiguity here instead of editing a baseline.
            </Empty>
          ) : (
            <div
              className="table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Clarification requests"
            >
              <table>
                <thead>
                  <tr>
                    <th>Question</th>
                    <th>Status</th>
                    <th>Assigned</th>
                    <th>Due</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {clarifications.map((row) => (
                    <tr key={row.id}>
                      <td>
                        {row.subject}
                        <small>{row.question}</small>
                      </td>
                      <td>
                        <Badge>{row.status}</Badge>
                        {row.response && <small>{row.response}</small>}
                      </td>
                      <td>
                        <small>
                          {users.find((user) => user.id === row.assigned_to_id)?.email ||
                            'Unassigned'}
                        </small>
                      </td>
                      <td>
                        <small>
                          {row.due_at
                            ? new Date(row.due_at).toLocaleDateString('en-ZA')
                            : 'Not set'}
                        </small>
                      </td>
                      <td>
                        <ClarificationAction p={p} row={row} users={users} />
                        <Attachments p={p} entityType="clarification_requests" entityId={row.id} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </Load>

      {canRegister && <StatutoryForm p={p} />}
      <Load error={instrumentsData.error} data={instrumentsData.data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Statutory instrument register</h2>
              <p>
                Reference records with source provenance. Applicability requires authorised human
                review.
              </p>
            </div>
            <span className="count">{instruments.length} records</span>
          </div>
          <p className="muted small">
            MineAssure does not determine legal compliance. Applicability and legal interpretation
            require authorised professional review.
          </p>
          {!instruments.length ? (
            <Empty>No statutory instruments registered for this site yet.</Empty>
          ) : (
            <div
              className="table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Statutory instruments"
            >
              <table>
                <thead>
                  <tr>
                    <th>Instrument</th>
                    <th>Verification</th>
                    <th>Applicability</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {instruments.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <button type="button" onClick={() => setSelectedSI(row.id)}>
                          {row.title}
                        </button>
                        <small>
                          {row.si_number} · {row.si_year} · version {row.document_version}
                        </small>
                      </td>
                      <td>
                        <Badge>{row.verification_status}</Badge>
                        <small>{row.status}</small>
                      </td>
                      <td>
                        <Badge>{row.applicability_status}</Badge>
                        {row.applicability_rationale && (
                          <small>{row.applicability_rationale}</small>
                        )}
                      </td>
                      <td>
                        <ApplicabilityAction p={p} row={row} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {selectedSI && (
            <InstrumentDetail
              p={p}
              instrumentId={selectedSI}
              obligations={obligations.filter((row) => row.statutory_instrument_id === selectedSI)}
              users={users}
            />
          )}
        </section>
      </Load>

      <Load error={obligationsData.error} data={obligationsData.data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Regulatory obligations</h2>
              <p>
                Evidence tracking for mapped provisions. Evidence status is never a compliance
                conclusion.
              </p>
            </div>
            <span className="count">{obligations.length} records</span>
          </div>
          {!obligations.length ? (
            <Empty>No obligations mapped yet. Select an instrument above to map a provision.</Empty>
          ) : (
            <div
              className="table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Regulatory obligations"
            >
              <table>
                <thead>
                  <tr>
                    <th>Obligation</th>
                    <th>Status</th>
                    <th>Evidence</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {obligations.map((row) => (
                    <tr key={row.id}>
                      <td>
                        {row.provision_ref} · {row.summary}
                        <small>
                          {instruments.find((item) => item.id === row.statutory_instrument_id)
                            ?.title || row.statutory_instrument_id}
                          {row.impact_review_required ? ' · impact review required' : ''}
                        </small>
                      </td>
                      <td>
                        <Badge>{row.status}</Badge>
                        {row.due_bucket && (
                          <small>
                            {String(row.due_bucket).replaceAll('_', ' ')}
                            {row.days_until_due != null ? ` · ${row.days_until_due} days` : ''}
                          </small>
                        )}
                      </td>
                      <td>
                        <Badge>{row.evidence_status}</Badge>
                        {row.evidence_refs && <small>{row.evidence_refs}</small>}
                      </td>
                      <td>
                        <ObligationAction p={p} row={row} />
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

function ChangeForm({ p, contracts }: { p: Props; contracts: Row[] }) {
  return (
    <section className="panel form-panel">
      <div className="panel-heading">
        <div>
          <h2>Raise a contract change</h2>
          <p>Draft only until a distinct approver approves and the change is implemented.</p>
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const form = e.currentTarget
          p.act(async () => {
            await api('/change-requests', p.token, {
              org_id: p.scope.org_id,
              site_id: p.scope.site_id,
              ...formValues(form),
            })
            form.reset()
          }, 'Change request drafted. No contract baseline has changed.')
        }}
      >
        <div className="form-grid">
          <Field label="Contract">
            <select name="contract_id" required defaultValue="">
              <option value="">Select a contract</option>
              {contracts.map((contract) => (
                <option key={contract.id} value={contract.id}>
                  {contract.title}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Title">
            <input name="title" required maxLength={200} placeholder="Extra weekend shift" />
          </Field>
          <Field label="Category">
            <select name="category" defaultValue="scope">
              <option value="scope">Scope</option>
              <option value="rate">Rate</option>
              <option value="schedule">Schedule</option>
              <option value="equipment">Equipment</option>
              <option value="instruction">Instruction</option>
            </select>
          </Field>
          <Field label="Urgency">
            <select name="urgency" defaultValue="normal">
              <option value="low">Low</option>
              <option value="normal">Normal</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </Field>
          <Field label="Affected work code">
            <input name="affected_work_code" maxLength={200} placeholder="EQ-HIRE" />
          </Field>
          <Field label="Rate delta">
            <input name="rate_delta" type="number" step="0.01" placeholder="Optional" />
          </Field>
          <Field label="Requested effective date">
            <input name="requested_effective_at" type="datetime-local" />
          </Field>
          <Field label="Cost impact">
            <input name="cost_impact_amount" type="number" step="0.01" placeholder="Optional" />
          </Field>
          <Field label="Current state">
            <input
              name="current_state"
              required
              maxLength={10000}
              placeholder="What the approved baseline says today"
            />
          </Field>
          <Field label="Proposed change">
            <input
              name="proposed_change"
              required
              maxLength={10000}
              placeholder="What should change"
            />
          </Field>
          <Field label="Reason">
            <input name="reason" required maxLength={10000} placeholder="Business justification" />
          </Field>
          <Field label="Supporting document refs">
            <input
              name="supporting_document_refs"
              maxLength={4000}
              placeholder="File or correspondence references"
            />
          </Field>
        </div>
        <div className="form-actions">
          <p className="muted small">
            Implementation after distinct approval creates a new approved contract version.
          </p>
          <button className="primary" disabled={p.busy || !contracts.length}>
            Draft change
          </button>
        </div>
      </form>
    </section>
  )
}

function ChangeAction({ p, row, users }: { p: Props; row: Row; users: Row[] }) {
  const next = CHANGE_NEXT[row.status] || []
  const [target, setTarget] = useState('')
  if (!next.length) return <span className="muted">Closed</span>
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const values = formValues(e.currentTarget)
        p.act(
          async () => {
            await api(`/change-requests/${row.id}/transition`, p.token, {
              status: target,
              expected_revision: row.revision,
              note: values.note || null,
              decision_notes: values.note || null,
              assigned_reviewer_id: values.assigned_reviewer_id || null,
            })
            setTarget('')
          },
          `Change request moved to ${target.replaceAll('_', ' ')}.`
        )
      }}
    >
      <select
        aria-label="Next change state"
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
      {!!users.length && (
        <select name="assigned_reviewer_id" aria-label="Assigned reviewer" defaultValue="">
          <option value="">Reviewer optional</option>
          {users.map((user) => (
            <option key={user.id} value={user.id}>
              {user.email}
            </option>
          ))}
        </select>
      )}
      <input
        name="note"
        aria-label="Decision or transition note"
        placeholder={
          target === 'approved' || target === 'rejected'
            ? 'Decision note required'
            : 'Note optional'
        }
        required={target === 'approved' || target === 'rejected'}
        minLength={3}
      />
      <button disabled={p.busy || !target}>Apply</button>
    </form>
  )
}

function ClarificationForm({
  p,
  contracts,
  changes,
  instruments,
}: {
  p: Props
  contracts: Row[]
  changes: Row[]
  instruments: Row[]
}) {
  return (
    <section className="panel form-panel">
      <div className="panel-heading">
        <div>
          <h2>Raise a clarification</h2>
          <p>Record ambiguity without amending scope, rate or any other entitlement.</p>
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const form = e.currentTarget
          p.act(async () => {
            await api('/clarification-requests', p.token, {
              org_id: p.scope.org_id,
              site_id: p.scope.site_id,
              ...formValues(form),
            })
            form.reset()
          }, 'Clarification drafted. No contract term has changed.')
        }}
      >
        <div className="form-grid">
          <Field label="Subject">
            <input name="subject" required maxLength={200} placeholder="Weekend rate basis" />
          </Field>
          <Field label="Category">
            <select name="category" defaultValue="contract_interpretation">
              <option value="contract_interpretation">Contract interpretation</option>
              <option value="scope">Scope</option>
              <option value="rate_or_unit">Rate or unit</option>
              <option value="measurement_method">Measurement method</option>
              <option value="operational_record">Operational record</option>
              <option value="invoice_support">Invoice support</option>
              <option value="document_conflict">Document conflict</option>
              <option value="regulatory_reference">Regulatory reference</option>
            </select>
          </Field>
          <Field label="Contract optional">
            <select name="contract_id" defaultValue="">
              <option value="">No contract link</option>
              {contracts.map((contract) => (
                <option key={contract.id} value={contract.id}>
                  {contract.title}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Linked change optional">
            <select name="linked_change_request_id" defaultValue="">
              <option value="">No linked change</option>
              {changes.map((change) => (
                <option key={change.id} value={change.id}>
                  {change.title}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Statutory instrument optional">
            <select name="statutory_instrument_id" defaultValue="">
              <option value="">No instrument link</option>
              {instruments.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.si_number} {item.si_year} · {item.title}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Response due">
            <input name="due_at" type="date" />
          </Field>
          <Field label="Clause or record in question">
            <input
              name="clause_reference"
              maxLength={2000}
              placeholder="Clause, ticket or record reference"
            />
          </Field>
          <Field label="Question">
            <input
              name="question"
              required
              minLength={3}
              maxLength={10000}
              placeholder="Exact question to answer"
            />
          </Field>
        </div>
        <div className="form-actions">
          <p className="muted small">
            If the answer changes scope, cost or time, raise a separate change request.
          </p>
          <button className="primary" disabled={p.busy}>
            Draft clarification
          </button>
        </div>
      </form>
    </section>
  )
}

function ClarificationAction({ p, row, users }: { p: Props; row: Row; users: Row[] }) {
  const next = CLARIFICATION_NEXT[row.status] || []
  const [target, setTarget] = useState('')
  if (!next.length) return <span className="muted">Closed</span>
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const values = formValues(e.currentTarget)
        p.act(
          async () => {
            await api(`/clarification-requests/${row.id}/transition`, p.token, {
              status: target,
              expected_revision: row.revision,
              note: values.note || null,
              assigned_to_id: values.assigned_to_id || null,
              response: values.response || null,
              resolution_summary: values.resolution_summary || values.note || null,
            })
            setTarget('')
          },
          `Clarification moved to ${target.replaceAll('_', ' ')}.`
        )
      }}
    >
      <select
        aria-label="Next clarification state"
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
      {target === 'assigned' && (
        <select name="assigned_to_id" aria-label="Assigned user" required defaultValue="">
          <option value="">Select assignee</option>
          {users.map((user) => (
            <option key={user.id} value={user.id}>
              {user.email}
            </option>
          ))}
        </select>
      )}
      {target === 'response_received' && (
        <input name="response" required minLength={3} placeholder="Response text" />
      )}
      {target === 'resolved' && (
        <input name="resolution_summary" required minLength={3} placeholder="Resolution summary" />
      )}
      {target !== 'resolved' && target !== 'response_received' && (
        <input name="note" placeholder="Note" />
      )}
      <button disabled={p.busy || !target}>Apply</button>
    </form>
  )
}

function StatutoryForm({ p }: { p: Props }) {
  return (
    <section className="panel form-panel">
      <div className="panel-heading">
        <div>
          <h2>Register a statutory instrument</h2>
          <p>Source fields are fixed at registration. Amendments become new linked records.</p>
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const form = e.currentTarget
          p.act(async () => {
            await api('/statutory-instruments', p.token, {
              org_id: p.scope.org_id,
              site_id: p.scope.site_id,
              ...formValues(form),
            })
            form.reset()
          }, 'Statutory instrument registered for human review.')
        }}
      >
        <div className="form-grid">
          <Field label="Title">
            <input name="title" required maxLength={200} placeholder="Instrument title" />
          </Field>
          <Field label="SI number">
            <input name="si_number" required maxLength={200} placeholder="SI 12" />
          </Field>
          <Field label="Year">
            <input name="si_year" type="number" required min={1900} max={2100} />
          </Field>
          <Field label="Issuing authority">
            <input
              name="issuing_authority"
              required
              maxLength={200}
              placeholder="Issuing authority"
            />
          </Field>
          <Field label="Enabling act optional">
            <input name="enabling_act" maxLength={200} />
          </Field>
          <Field label="Effective date">
            <input name="effective_date" type="date" />
          </Field>
          <Field label="Status">
            <select name="status" defaultValue="unknown">
              <option value="current">Current</option>
              <option value="amended">Amended</option>
              <option value="repealed">Repealed</option>
              <option value="superseded">Superseded</option>
              <option value="unknown">Unknown</option>
            </select>
          </Field>
          <Field label="Verification">
            <select name="verification_status" defaultValue="user_uploaded_unverified">
              <option value="official_verified">Official source verified</option>
              <option value="user_uploaded_unverified">User uploaded unverified</option>
              <option value="missing_source">Missing source</option>
            </select>
          </Field>
          <Field label="Source URL">
            <input
              name="source_url"
              type="url"
              maxLength={1000}
              placeholder="Official source URL"
            />
          </Field>
          <Field label="Source file ref">
            <input name="source_file_ref" maxLength={200} placeholder="Controlled file reference" />
          </Field>
          <Field label="Tags">
            <input name="tags" maxLength={1000} placeholder="safety, drilling" />
          </Field>
        </div>
        <div className="form-actions">
          <p className="muted small">
            Registration preserves provenance. It does not assess applicability or compliance.
          </p>
          <button className="primary" disabled={p.busy}>
            Register instrument
          </button>
        </div>
      </form>
    </section>
  )
}

function ApplicabilityAction({ p, row }: { p: Props; row: Row }) {
  const [status, setStatus] = useState('')
  if (!p.can('tenant_admin', 'contract_approver')) return <span className="muted">Review only</span>
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const values = formValues(e.currentTarget)
        p.act(async () => {
          await api(`/statutory-instruments/${row.id}/applicability`, p.token, {
            applicability_status: status,
            rationale: values.rationale || null,
            expected_revision: row.revision,
          })
          setStatus('')
        }, 'Applicability assessment recorded for human review.')
      }}
    >
      <select
        aria-label="Applicability status"
        value={status}
        onChange={(e) => setStatus(e.target.value)}
        required
      >
        <option value="">Assess as</option>
        <option value="under_review">Under review</option>
        <option value="considered_applicable">Considered applicable</option>
        <option value="considered_not_applicable">Considered not applicable</option>
        <option value="requires_legal_review">Requires legal review</option>
        <option value="not_assessed">Not assessed</option>
      </select>
      <input name="rationale" placeholder="Rationale" maxLength={4000} />
      <button disabled={p.busy || !status}>Record</button>
    </form>
  )
}

function InstrumentDetail({
  p,
  instrumentId,
  obligations,
  users,
}: {
  p: Props
  instrumentId: string
  obligations: Row[]
  users: Row[]
}) {
  const detail = useData(`/statutory-instruments/${instrumentId}`, p.token, p.revision)
  const instrument: Row = detail.data || {}
  return (
    <section className="panel" style={{ marginTop: 16 }}>
      <div className="panel-heading">
        <div>
          <h2>Instrument detail</h2>
          <p>
            {instrument.title || 'Loading instrument'} · {obligations.length} mapped obligations
          </p>
        </div>
      </div>
      <Load error={detail.error} data={detail.data}>
        <>
          <p className="muted small">
            Source {instrument.verification_status || 'unknown'} · Version{' '}
            {instrument.document_version || '1'} · Applicability{' '}
            {String(instrument.applicability_status || 'not assessed').replaceAll('_', ' ')}
          </p>
          {p.can('tenant_admin', 'contract_approver') && (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  const form = e.currentTarget
                  p.act(async () => {
                    await api(
                      `/statutory-instruments/${instrumentId}/amendments`,
                      p.token,
                      formValues(form)
                    )
                    form.reset()
                  }, 'Amendment registered and linked obligations flagged for impact review.')
                }}
              >
                <div className="form-grid">
                  <Field label="Amended title">
                    <input
                      name="title"
                      required
                      maxLength={200}
                      defaultValue={`${instrument.title || ''} amended`}
                    />
                  </Field>
                  <Field label="SI number">
                    <input
                      name="si_number"
                      required
                      maxLength={200}
                      defaultValue={instrument.si_number || ''}
                    />
                  </Field>
                  <Field label="Year">
                    <input
                      name="si_year"
                      type="number"
                      required
                      min={1900}
                      max={2100}
                      defaultValue={instrument.si_year || ''}
                    />
                  </Field>
                  <Field label="Relationship">
                    <select name="relationship_type" defaultValue="amends">
                      <option value="amends">Amends</option>
                      <option value="repeals">Repeals</option>
                      <option value="replaces">Replaces</option>
                      <option value="consolidates">Consolidates</option>
                      <option value="supersedes">Supersedes</option>
                    </select>
                  </Field>
                  <Field label="New source URL">
                    <input name="source_url" type="url" maxLength={1000} />
                  </Field>
                </div>
                <div className="form-actions">
                  <button disabled={p.busy}>Register amendment</button>
                </div>
              </form>

              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  const form = e.currentTarget
                  p.act(async () => {
                    await api('/regulatory-obligations', p.token, {
                      org_id: p.scope.org_id,
                      site_id: p.scope.site_id,
                      statutory_instrument_id: instrumentId,
                      ...formValues(form),
                    })
                    form.reset()
                  }, 'Obligation mapped for evidence tracking.')
                }}
                style={{ marginTop: 16 }}
              >
                <div className="form-grid">
                  <Field label="Provision ref">
                    <input name="provision_ref" required maxLength={200} placeholder="Section 4" />
                  </Field>
                  <Field label="Summary">
                    <input
                      name="summary"
                      required
                      minLength={3}
                      maxLength={10000}
                      placeholder="Plain language internal summary"
                    />
                  </Field>
                  <UserSelect label="Responsible owner" name="responsible_owner_id" users={users} />
                  <UserSelect label="Control owner" name="control_owner_id" users={users} />
                  <Field label="Activity">
                    <input name="activity" maxLength={200} />
                  </Field>
                  <Field label="Required evidence">
                    <input name="required_evidence" maxLength={4000} />
                  </Field>
                  <Field label="Due date">
                    <input name="due_at" type="date" />
                  </Field>
                </div>
                <div className="form-actions">
                  <button className="primary" disabled={p.busy}>
                    Map obligation
                  </button>
                </div>
              </form>
              <Attachments p={p} entityType="statutory_instruments" entityId={instrumentId} />
            </>
          )}
        </>
      </Load>
    </section>
  )
}

function ObligationAction({ p, row }: { p: Props; row: Row }) {
  if (!p.can('tenant_admin', 'contract_approver', 'operations_verifier'))
    return <span className="muted">No action</span>
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const form = e.currentTarget
        const values = formValues(form)
        p.act(async () => {
          await api(
            `/regulatory-obligations/${row.id}`,
            p.token,
            {
              expected_revision: row.revision,
              status: values.status,
              evidence_status: values.evidence_status,
              evidence_refs: values.evidence_refs || null,
              due_at: values.due_at || null,
              clear_impact_review: Boolean(
                (form.elements.namedItem('clear_impact_review') as HTMLInputElement)?.checked
              ),
              note: values.note || null,
            },
            'PATCH'
          )
          form.reset()
        }, 'Obligation evidence status recorded.')
      }}
    >
      <select name="status" aria-label="Obligation status" defaultValue={row.status}>
        <option value="open">Open</option>
        <option value="under_review">Under review</option>
        <option value="evidence_attached">Evidence attached</option>
        <option value="closed">Closed</option>
        <option value="withdrawn">Withdrawn</option>
      </select>
      <select
        name="evidence_status"
        aria-label="Evidence status"
        defaultValue={row.evidence_status}
      >
        <option value="not_started">Not started</option>
        <option value="incomplete">Incomplete</option>
        <option value="attached">Attached</option>
        <option value="reviewed">Reviewed</option>
      </select>
      <input
        name="evidence_refs"
        aria-label="Evidence references"
        placeholder="Evidence refs"
        defaultValue={row.evidence_refs || ''}
      />
      {row.impact_review_required && (
        <label>
          <input type="checkbox" name="clear_impact_review" /> Impact reviewed
        </label>
      )}
      <button disabled={p.busy}>Update</button>
    </form>
  )
}

function DeadlinesPanel({ p, users }: { p: Props; users: Row[] }) {
  const { data, error } = useData(
    `/governance/deadlines?${p.query}&within_days=30`,
    p.token,
    p.revision
  )
  const items: Row[] = data?.items || []
  const emailFor = (id: string) => users.find((user) => user.id === id)?.email || 'Unassigned'
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>Deadlines in the next 30 days</h2>
          <p>Overdue and due soon obligations, clarifications and impact tasks.</p>
        </div>
        <span className="count">{items.length} due</span>
      </div>
      <Load error={error} data={data}>
        {!items.length ? (
          <Empty>No governance deadlines fall in the next 30 days.</Empty>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Governance deadlines">
            <table>
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Due</th>
                  <th>Status</th>
                  <th>Assignee</th>
                </tr>
              </thead>
              <tbody>
                {items.map((row) => (
                  <tr key={`${row.kind}-${row.id}`}>
                    <td>
                      {row.title}
                      <small>{String(row.kind).replaceAll('_', ' ')}</small>
                    </td>
                    <td>
                      <Badge>{row.due_bucket}</Badge>
                      <small>
                        {row.due_at ? new Date(row.due_at).toLocaleDateString('en-ZA') : ''}
                        {row.days_until_due != null ? ` · ${row.days_until_due} days` : ''}
                      </small>
                    </td>
                    <td>
                      <Badge>{row.status}</Badge>
                    </td>
                    <td>
                      <small>{emailFor(row.assignee_user_id)}</small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
    </section>
  )
}

function ImpactTasksPanel({ p, users }: { p: Props; users: Row[] }) {
  const { data, error } = useData(`/impact-review-tasks?${p.query}`, p.token, p.revision)
  const rows = asRows(data)
  const emailFor = (id: string) => users.find((user) => user.id === id)?.email || 'Unassigned'
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>Statutory impact review tasks</h2>
          <p>Human review of obligations, contracts and open findings affected by an amendment.</p>
        </div>
        <span className="count">
          {rows.filter((row) => row.status === 'open' || row.status === 'under_review').length} open
        </span>
      </div>
      <Load error={error} data={data}>
        {!rows.length ? (
          <Empty>
            No impact review tasks. Registering a statutory amendment creates review tasks.
          </Empty>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Impact review tasks">
            <table>
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Subject</th>
                  <th>Assignee</th>
                  <th>Due</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.title}
                      <small>
                        <Badge>{row.status}</Badge>
                      </small>
                    </td>
                    <td>
                      <small>{String(row.subject_type).replaceAll('_', ' ')}</small>
                    </td>
                    <td>
                      <small>{emailFor(row.assignee_user_id)}</small>
                    </td>
                    <td>
                      <small>
                        {row.due_at ? new Date(row.due_at).toLocaleDateString('en-ZA') : 'Not set'}
                      </small>
                    </td>
                    <td>
                      <ImpactTaskAction p={p} row={row} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
    </section>
  )
}

function ImpactTaskAction({ p, row }: { p: Props; row: Row }) {
  const [target, setTarget] = useState('')
  if (row.status === 'completed' || row.status === 'withdrawn')
    return <span className="muted">Closed</span>
  const options =
    row.status === 'open' ? ['under_review', 'completed', 'withdrawn'] : ['completed', 'withdrawn']
  return (
    <form
      className="inline-form"
      onSubmit={(e) => {
        e.preventDefault()
        const values = formValues(e.currentTarget)
        p.act(
          async () => {
            await api(`/impact-review-tasks/${row.id}/transition`, p.token, {
              status: target,
              expected_revision: row.revision,
              resolution_notes: values.resolution_notes || null,
            })
            setTarget('')
          },
          `Impact task moved to ${target.replaceAll('_', ' ')}.`
        )
      }}
    >
      <select
        aria-label="Next impact task state"
        value={target}
        onChange={(e) => setTarget(e.target.value)}
        required
      >
        <option value="">Next state</option>
        {options.map((state) => (
          <option key={state} value={state}>
            {state.replaceAll('_', ' ')}
          </option>
        ))}
      </select>
      <input
        name="resolution_notes"
        aria-label="Completion or transition notes"
        placeholder={target === 'completed' ? 'Completion notes required' : 'Notes optional'}
        required={target === 'completed'}
        minLength={3}
      />
      <button disabled={p.busy || !target}>Apply</button>
    </form>
  )
}

function NotificationsPanel({ p }: { p: Props }) {
  const { data, error } = useData(`/notifications?${p.query}`, p.token, p.revision)
  const rows = asRows(data)
  const unread = rows.filter((row) => !row.read_at)
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>Notifications</h2>
          <p>Assignment, response, decision and impact review work addressed to you.</p>
        </div>
        <span className="count">{unread.length} unread</span>
      </div>
      <Load error={error} data={data}>
        {!rows.length ? (
          <Empty>No notifications for this user in this site.</Empty>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Notifications">
            <table>
              <thead>
                <tr>
                  <th>Notification</th>
                  <th>Kind</th>
                  <th>Received</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.title}
                      {row.body && <small>{row.body}</small>}
                    </td>
                    <td>
                      <Badge>{row.kind}</Badge>
                    </td>
                    <td>
                      <small>
                        {row.created_at ? new Date(row.created_at).toLocaleString('en-ZA') : ''}
                      </small>
                    </td>
                    <td>
                      {row.read_at ? (
                        <span className="muted">Read</span>
                      ) : (
                        <button
                          disabled={p.busy}
                          onClick={() =>
                            p.act(
                              () => api(`/notifications/${row.id}/read`, p.token, {}),
                              'Notification marked read.'
                            )
                          }
                        >
                          Mark read
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
      {!!unread.length && (
        <div className="form-actions">
          <button
            disabled={p.busy}
            onClick={() =>
              p.act(
                () => api('/notifications/read-all', p.token, {}, undefined),
                'All notifications marked read.'
              )
            }
          >
            Mark all read
          </button>
        </div>
      )}
    </section>
  )
}

function ApprovalPolicyPanel({ p }: { p: Props }) {
  const { data, error } = useData(`/governance/approval-policy?${p.query}`, p.token, p.revision)
  if (!p.can('tenant_admin')) {
    return (
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Approval policy</h2>
            <p>Senior approval thresholds are configured by a tenant administrator.</p>
          </div>
        </div>
        {data?.exists && (
          <p className="muted small">
            Senior approval above {data.change_threshold_amount} {data.threshold_currency || ''}
            {data.senior_approval_required_above_threshold ? ' is required.' : ' is not required.'}
          </p>
        )}
      </section>
    )
  }
  return (
    <section className="panel form-panel">
      <div className="panel-heading">
        <div>
          <h2>Approval policy</h2>
          <p>Changes above the threshold require a finance approver or tenant administrator.</p>
        </div>
        <span className="count">{data?.exists ? 'Configured' : 'Not configured'}</span>
      </div>
      <Load error={error} data={data}>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const form = e.currentTarget
            const values = formValues(form)
            const senior = (
              form.elements.namedItem(
                'senior_approval_required_above_threshold'
              ) as HTMLInputElement
            )?.checked
            p.act(async () => {
              await api(
                '/governance/approval-policy',
                p.token,
                {
                  org_id: p.scope.org_id,
                  site_id: p.scope.site_id,
                  change_threshold_amount: values.change_threshold_amount || null,
                  threshold_currency: values.threshold_currency || null,
                  senior_approval_required_above_threshold: Boolean(senior),
                },
                'PUT'
              )
              form.reset()
            }, 'Approval policy saved for this site.')
          }}
        >
          <div className="form-grid">
            <Field label="Senior threshold amount">
              <input
                name="change_threshold_amount"
                type="number"
                min="0"
                step="0.01"
                defaultValue={data?.change_threshold_amount || ''}
              />
            </Field>
            <Field label="Threshold currency">
              <input
                name="threshold_currency"
                maxLength={3}
                defaultValue={data?.threshold_currency || 'USD'}
              />
            </Field>
            <Field label="Require senior approval above threshold">
              <input
                name="senior_approval_required_above_threshold"
                type="checkbox"
                defaultChecked={Boolean(data?.senior_approval_required_above_threshold)}
              />
            </Field>
          </div>
          <div className="form-actions">
            <p className="muted small">
              A cost currency mismatch against the threshold also routes approval to a senior
              approver.
            </p>
            <button className="primary" disabled={p.busy}>
              Save policy
            </button>
          </div>
        </form>
      </Load>
    </section>
  )
}

function Attachments({
  p,
  entityType,
  entityId,
}: {
  p: Props
  entityType: string
  entityId: string
}) {
  const { data } = useData(`/governance/${entityType}/${entityId}/attachments`, p.token, p.revision)
  const rows = asRows(data)
  return (
    <div className="attachment-box">
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault()
          const form = e.currentTarget
          p.act(async () => {
            const response = await fetch(
              `${base}/governance/${entityType}/${entityId}/attachments`,
              {
                method: 'POST',
                headers: { Authorization: `Bearer ${p.token}` },
                body: new FormData(form),
              }
            )
            const payload = await response.json().catch(() => null)
            if (!response.ok) {
              throw new Error(
                typeof payload?.detail === 'string'
                  ? payload.detail
                  : `Attachment upload failed (${response.status}).`
              )
            }
            form.reset()
          }, 'Attachment stored after quarantine checks.')
        }}
      >
        <input
          name="file"
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.txt"
          aria-label="Attachment file"
          required
        />
        <select name="category" aria-label="Attachment category" defaultValue="supporting">
          <option value="supporting">Supporting</option>
          <option value="source">Source</option>
          <option value="response">Response</option>
          <option value="evidence">Evidence</option>
          <option value="correspondence">Correspondence</option>
          <option value="quotation">Quotation</option>
          <option value="calculation">Calculation</option>
          <option value="drawing">Drawing</option>
          <option value="other">Other</option>
        </select>
        <button disabled={p.busy}>Attach</button>
      </form>
      {!!rows.length && (
        <div>
          {rows.map((row) => (
            <div key={row.id}>
              <button
                type="button"
                className="link-button"
                onClick={() =>
                  p.act(
                    () =>
                      download(
                        `/governance/attachments/${row.id}/download`,
                        p.token,
                        row.filename || 'attachment'
                      ),
                    'Attachment downloaded.'
                  )
                }
              >
                {row.filename} ↗
              </button>
              <small>
                {row.category} · {row.scan_status || 'unscanned'} · {row.size_bytes} bytes
              </small>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
