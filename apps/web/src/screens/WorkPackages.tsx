import { api } from '../api'
import type { Row } from '../api'
import { UnitSelect } from '../components/UnitSelect'
import { useData } from '../hooks'
import type { Props } from '../hooks'
import { Badge, Empty, Field, Load } from '../views'

function asRows(data: unknown): Row[] {
  return Array.isArray(data) ? data : []
}

export function WorkPackages(p: Props) {
  const packagesData = useData(`/work-packages?${p.query}`, p.token, p.revision)
  const contractsData = useData(`/contracts?${p.query}`, p.token, p.revision)
  const usersData = useData(`/admin/users?${p.query}`, p.token, p.revision)
  const packages = asRows(packagesData.data)
  const contracts = asRows(contractsData.data)
  const users: Row[] = Array.from(
    new Map(
      asRows(usersData.data).map((user) => [
        user.id,
        { ...user, roles: user.roles || (user.role ? [user.role] : []) },
      ])
    ).values()
  )
  const canManage = p.can('contract_preparer', 'contract_approver', 'tenant_admin')
  const contractTitle = (id: string) =>
    contracts.find((contract) => contract.id === id)?.title || id
  const userEmail = (id: string) => users.find((user) => user.id === id)?.email || 'Unassigned'

  return (
    <>
      {canManage && (
        <section className="panel form-panel">
          <div className="panel-heading">
            <div>
              <h2>Plan a work package</h2>
              <p>
                Planned scope for evidence and progress. Pricing still comes from the approved
                contract.
              </p>
            </div>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const form = e.currentTarget
              const values: Record<string, string> = {}
              for (const [key, value] of new FormData(form)) {
                if (typeof value === 'string' && value !== '') values[key] = value
              }
              p.act(async () => {
                await api('/work-packages', p.token, {
                  org_id: p.scope.org_id,
                  site_id: p.scope.site_id,
                  ...values,
                })
                form.reset()
              }, 'Work package planned under the contract.')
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
              <Field label="Code">
                <input name="code" required maxLength={200} placeholder="DRILL-001" />
              </Field>
              <Field label="Name">
                <input
                  name="name"
                  required
                  maxLength={200}
                  placeholder="Exploration drilling programme"
                />
              </Field>
              <Field label="Planned quantity">
                <input name="planned_quantity" type="number" min="0.01" step="0.01" required />
              </Field>
              <Field label="Unit">
                <UnitSelect />
              </Field>
              <Field label="Verifier">
                <select name="verifier_user_id" defaultValue="">
                  <option value="">Select a verifier</option>
                  {users.map((user) => (
                    <option key={user.id} value={user.id}>
                      {user.email}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Planned start">
                <input name="planned_start_at" type="date" />
              </Field>
              <Field label="Planned end">
                <input name="planned_end_at" type="date" />
              </Field>
              <Field label="Required evidence">
                <input
                  name="required_evidence"
                  maxLength={4000}
                  placeholder="Daily logs and sample dispatch records"
                />
              </Field>
              <Field label="Description">
                <input name="description" maxLength={4000} />
              </Field>
            </div>
            <div className="form-actions">
              <p className="muted small">
                Attested quantities update remaining scope without changing the contract price.
              </p>
              <button className="primary" disabled={p.busy || !contracts.length}>
                Plan package
              </button>
            </div>
          </form>
        </section>
      )}

      <Load error={packagesData.error} data={packagesData.data}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Work packages</h2>
              <p>Planned quantity beside independently attested progress.</p>
            </div>
            <span className="count">{packages.length} records</span>
          </div>
          {!packages.length ? (
            <Empty>No work packages planned in this site yet.</Empty>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Work packages">
              <table>
                <thead>
                  <tr>
                    <th>Package</th>
                    <th>Planned</th>
                    <th>Attested</th>
                    <th>Verifier</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {packages.map((row) => (
                    <tr key={row.id}>
                      <td>
                        {row.name}
                        <small>
                          {row.code} · {contractTitle(row.contract_id)}
                        </small>
                      </td>
                      <td>
                        {row.planned_quantity} {row.unit}
                        <small>
                          Remaining attested {row.remaining_attested_quantity} {row.unit}
                        </small>
                      </td>
                      <td>
                        {row.attested_quantity} {row.unit}
                      </td>
                      <td>
                        <small>{userEmail(row.verifier_user_id)}</small>
                      </td>
                      <td>
                        <Badge>{row.status}</Badge>
                      </td>
                      <td>
                        {canManage ? (
                          <form
                            className="inline-form"
                            onSubmit={(e) => {
                              e.preventDefault()
                              const values = Object.fromEntries(
                                [...new FormData(e.currentTarget)].filter(
                                  ([, value]) => typeof value === 'string' && value !== ''
                                )
                              )
                              p.act(async () => {
                                await api(
                                  `/work-packages/${row.id}`,
                                  p.token,
                                  {
                                    expected_revision: row.revision,
                                    status: values.status || undefined,
                                    planned_quantity: values.planned_quantity || undefined,
                                  },
                                  'PATCH'
                                )
                              }, 'Work package updated.')
                            }}
                          >
                            <select
                              name="status"
                              aria-label="Work package status"
                              defaultValue={row.status}
                            >
                              <option value="planned">Planned</option>
                              <option value="active">Active</option>
                              <option value="completed">Completed</option>
                              <option value="cancelled">Cancelled</option>
                            </select>
                            <input
                              name="planned_quantity"
                              aria-label="Planned quantity"
                              type="number"
                              min="0.01"
                              step="0.01"
                              defaultValue={row.planned_quantity}
                            />
                            <button disabled={p.busy}>Update</button>
                          </form>
                        ) : (
                          <span className="muted">Review only</span>
                        )}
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
