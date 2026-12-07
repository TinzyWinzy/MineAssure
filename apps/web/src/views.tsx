import type { ReactNode } from 'react'

export function Badge({ children }: { children: ReactNode }) {
  return (
    <span className={`badge ${String(children)}`}>{String(children).replaceAll('_', ' ')}</span>
  )
}

export function Empty({
  children = 'No matching records in this site.',
}: {
  children?: ReactNode
}) {
  return (
    <div className="empty">
      <span>◇</span>
      <p>{children}</p>
    </div>
  )
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  )
}

export function Load({
  error,
  data,
  children,
}: {
  error: string
  data: unknown
  children: ReactNode
}) {
  return error ? (
    <div role="alert" className="error">
      {error}
    </div>
  ) : data === null ? (
    <div className="loading" role="status">
      Loading workspace records…
    </div>
  ) : (
    children
  )
}
