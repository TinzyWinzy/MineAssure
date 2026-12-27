import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from './api'
import type { Row } from './api'
import { descriptions, glyphs, sections } from './constants'
import type { Scope } from './hooks'
import { Administration } from './Administration'
import { FileCenter } from './FileCenter'
import { Empty } from './views'
import { InvoiceDetail } from './screens/InvoiceDetail'
import { DecisionHistory } from './screens/DecisionHistory'
import { Disputes } from './screens/Disputes'
import { ExecutiveDashboard } from './screens/ExecutiveDashboard'
import { Governance } from './screens/Governance'
import { Intelligence } from './screens/Intelligence'
import { Login } from './screens/Login'
import { Overview } from './screens/Overview'
import { PaymentAssurance } from './screens/PaymentAssurance'
import { Resource } from './screens/Resource'
import { Reversals } from './screens/Reversals'
import { Settings } from './screens/Settings'

export default function App() {
  const [token, setToken] = useState('')
  const [user, setUser] = useState<Row | null>(null)
  const [scope, setScope] = useState<Scope>({ org_id: 'org-demo', site_id: 'site-1' })
  const [sites, setSites] = useState<Row[]>([])
  const readPage = () => {
    try {
      return decodeURIComponent(location.hash.slice(1)) || 'Overview'
    } catch {
      return 'Overview'
    }
  }
  const [page, setPage] = useState(readPage())
  const [selected, setSelected] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const [menu, setMenu] = useState(false)
  const query = new URLSearchParams(scope).toString()
  const roles = (user?.memberships || [])
    .filter((m: Row) => m.org_id === scope.org_id && (!m.site_id || m.site_id === scope.site_id))
    .map((m: Row) => m.role)
  const can = (...allowed: string[]) => roles.some((r: string) => allowed.includes(r))
  useEffect(() => {
    const fn = () => {
      setPage(readPage())
      setSelected(null)
      setError('')
      setMenu(false)
    }
    window.addEventListener('hashchange', fn)
    return () => window.removeEventListener('hashchange', fn)
  }, [])
  const act = useCallback(async (fn: () => Promise<unknown>, message = 'Changes saved.') => {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      await fn()
      setNotice(message)
      setRevision((r) => r + 1)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }, [])
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    await act(async () => {
      const d = await api('/auth/dev-login', '', {
        email: f.get('email'),
        password: f.get('password'),
      })
      const [me, s] = await Promise.all([
        api('/auth/me', d.access_token),
        api('/sites', d.access_token),
      ])
      setUser(me)
      setSites(s)
      if (s.length) setScope({ org_id: s[0].org_id, site_id: s[0].id })
      setToken(d.access_token)
    }, 'Signed in to the synthetic pilot.')
  }
  useEffect(() => {
    if (!token) return
    let active = true
    api('/sites', token)
      .then((s) => {
        if (active) setSites(s)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [token, revision])
  if (!token) return <Login busy={busy} error={error} onSubmit={login} />
  const props = { token, userId: user?.id || '', scope, query, revision, busy, act, can }
  return (
    <div className="app">
      <a className="skip" href="#main-content">
        Skip to content
      </a>
      <aside className={menu ? 'sidebar open' : 'sidebar'}>
        <a className="brand" href="#Overview">
          <span className="brand-mark">M</span>MineAssure<span className="brand-dot">.</span>
        </a>
        <div className="workspace-label">Assurance workspace</div>
        <nav aria-label="Main navigation">
          {sections.map((s, i) => (
            <a
              key={s}
              href={`#${s}`}
              aria-current={page === s ? 'page' : undefined}
              className={page === s ? 'active' : ''}
            >
              <span aria-hidden="true">{glyphs[i]}</span>
              {s}
            </a>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className="status-dot" />
          Synthetic pilot<div>Nexus Agronomics</div>
          <small>Proof before approval.</small>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button
            className="mobile-toggle"
            onClick={() => setMenu(!menu)}
            aria-label="Toggle navigation"
          >
            ☰
          </button>
          <div className="breadcrumb">
            Workspace <span>/</span> <strong>{page}</strong>
          </div>
          <div className="top-actions">
            <select
              aria-label="Mine site"
              value={scope.site_id}
              onChange={(e) => {
                const s = sites.find((s) => s.id === e.target.value)
                if (s) {
                  setScope({ org_id: s.org_id, site_id: s.id })
                  setSelected(null)
                }
              }}
            >
              {sites.map((s) => (
                <option value={s.id} key={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <button
              className="avatar"
              aria-label={`Sign out ${user?.email}`}
              onClick={() => {
                setToken('')
                setUser(null)
                setError('')
                setSelected(null)
              }}
            >
              ↪
            </button>
          </div>
        </header>
        <div className="demo-banner">
          <span className="status-dot" />
          Demo data{' '}
          <span>
            All records are synthetic. Exports contain reviewed costs; no payments are initiated.
          </span>
        </div>
        <main id="main-content" className="content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                {sites.find((s) => s.id === scope.site_id)?.name || 'Pilot site'} / Multi-currency
              </div>
              <h1>
                {selected
                  ? 'Invoice review'
                  : page === 'Overview'
                    ? 'Clarity before commitment.'
                    : page}
              </h1>
              <p>{descriptions[page]}</p>
            </div>
            <div className="identity">
              <span className="avatar initials">
                {String(user?.email).slice(0, 2).toUpperCase()}
              </span>
              <div>
                {user?.email}
                <small>{roles.join(', ').replaceAll('_', ' ')}</small>
              </div>
            </div>
          </div>
          {error && (
            <div role="alert" className="error">
              {error}
              <button onClick={() => setError('')} aria-label="Dismiss error">
                ×
              </button>
            </div>
          )}
          {notice && (
            <div role="status" className="notice">
              {notice}
              <button onClick={() => setNotice('')} aria-label="Dismiss notice">
                ×
              </button>
            </div>
          )}
          {busy && (
            <div className="pending" role="status">
              Saving and refreshing records…
            </div>
          )}
          {selected ? (
            <InvoiceDetail {...props} id={selected} back={() => setSelected(null)} />
          ) : page === 'Overview' ? (
            <Overview {...props} open={setSelected} />
          ) : page === 'Executive' ? (
            <ExecutiveDashboard {...props} open={setSelected} />
          ) : page === 'Decision History' ? (
            <DecisionHistory {...props} />
          ) : page === 'Intelligence' ? (
            <Intelligence {...props} />
          ) : page === 'Files' ? (
            <FileCenter key={scope.site_id} {...props} openInvoice={setSelected} />
          ) : page === 'Settings' ? (
            <>
              <Settings user={user} sites={sites} />
              {can('tenant_admin') && <Administration {...props} userId={String(user?.id)} />}
            </>
          ) : page === 'Reversals' ? (
            <Reversals {...props} />
          ) : page === 'Disputes' ? (
            <Disputes {...props} />
          ) : page === 'Governance' ? (
            <Governance {...props} />
          ) : page === 'Payment Assurance' ? (
            <PaymentAssurance {...props} />
          ) : sections.includes(page) ? (
            <Resource key={page + scope.site_id} {...props} page={page} open={setSelected} />
          ) : (
            <Empty>Page not found. Select a page from the workspace navigation.</Empty>
          )}
        </main>
        <footer className="workspace-footer">
          <span>MineAssure · Nexus Agronomics</span>
          <span>Evidence → Review → Approved actuals</span>
        </footer>
      </div>
    </div>
  )
}
