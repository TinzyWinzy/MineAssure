import type { FormEvent } from 'react'
import { personas } from '../constants'
import { Field } from '../views'

export function Login({
  busy,
  error,
  onSubmit,
}: {
  busy: boolean
  error: string
  onSubmit: (e: FormEvent<HTMLFormElement>) => void
}) {
  return (
    <div className="login">
      <div className="login-story">
        <a className="brand" href="#Overview">
          <span className="brand-mark">M</span>MineAssure<span className="brand-dot">.</span>
        </a>
        <div>
          <span className="eyebrow">Nexus Agronomics / Proof-to-Pay</span>
          <h1>
            Every invoice.
            <br />
            Backed by evidence.
          </h1>
          <p>A clear line from approved contract terms to verified work and reviewed costs.</p>
          <div className="proof-strip">
            <span>Contract</span>
            <i>→</i>
            <span>Evidence</span>
            <i>→</i>
            <span>Assurance</span>
          </div>
        </div>
        <small>Built for accountable mine operations.</small>
      </div>
      <main className="login-form">
        <div className="demo-note">Synthetic pilot · Demo data only</div>
        <h2>Welcome to MineAssure</h2>
        <p>Sign in with a scoped pilot account.</p>
        <form onSubmit={onSubmit}>
          <Field label="Pilot account">
            <input
              name="email"
              type="email"
              list="pilot-accounts"
              defaultValue="ap@demo.local"
              autoComplete="username"
              required
            />
            <datalist id="pilot-accounts">
              {personas.map((p) => (
                <option key={p} value={`${p}@demo.local`} />
              ))}
            </datalist>
          </Field>
          <Field label="Password">
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              defaultValue="demo"
            />
          </Field>
          {error && (
            <div role="alert" className="error">
              {error}
            </div>
          )}
          <button className="primary wide" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in →'}
          </button>
        </form>
        <p className="muted small">
          Local development access only. Separate accounts enforce preparation, verification, and
          finance approval duties.
        </p>
      </main>
    </div>
  )
}
