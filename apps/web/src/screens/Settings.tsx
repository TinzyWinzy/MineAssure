import type { Row } from '../api'

export function Settings({ user, sites }: { user: Row | null; sites: Row[] }) {
  return (
    <section className="panel settings">
      <h2>Identity & access</h2>
      <dl>
        <dt>Signed-in account</dt>
        <dd>{user?.email}</dd>
        <dt>Accessible sites</dt>
        <dd>{sites.map((s) => s.name).join(', ')}</dd>
        <dt>Session</dt>
        <dd>Token held in memory; sign-in required after refresh.</dd>
        <dt>Pilot scope</dt>
        <dd>
          Hour, day, shift, tonne, metre, cubic metre, sample and trip · Multi-currency · Synthetic
          data
        </dd>
        <dt>Administration</dt>
        <dd>Tenant administrators manage local users, site grants and new sites below.</dd>
      </dl>
      <p className="muted">
        Production identity, retention, approval thresholds, and deployment jurisdiction require
        customer-specific configuration and review.
      </p>
    </section>
  )
}
