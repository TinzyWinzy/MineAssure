// Versioned API wire values; monetary business calculations remain on the server.
import type { paths } from './generated/api'

export type Row = Record<string, any>
export type ApiPath = keyof paths
export type ApiMethod = 'get' | 'post' | 'put' | 'patch' | 'delete'

type JsonContent<T> = T extends { content: { 'application/json': infer R } } ? R : unknown
type Success<R> = R extends { 200: infer A }
  ? JsonContent<A>
  : R extends { 201: infer B }
    ? JsonContent<B>
    : unknown
type Operation<P extends ApiPath, M extends ApiMethod> =
  paths[P] extends Record<M, infer O> ? O : never

/** Typed response for one generated operation. */
export type ApiResponse<P extends ApiPath, M extends ApiMethod> =
  Operation<P, M> extends { responses: infer R } ? Success<R> : unknown

/** Typed request body for one generated operation. */
export type ApiBody<P extends ApiPath, M extends ApiMethod> =
  Operation<P, M> extends { requestBody?: { content: { 'application/json': infer B } } } ? B : never

type StripPrefix<T> = T extends `/api/v1${infer S}` ? S : never
type ShortPath = StripPrefix<ApiPath>
type FullPath<S extends ShortPath> = Extract<ApiPath, `/api/v1${S}`>

export const base = import.meta.env.VITE_API_URL || '/api/v1'

async function request(
  path: string,
  token: string,
  body?: unknown,
  method?: 'GET' | 'PUT' | 'PATCH' | 'DELETE' | 'POST'
): Promise<any> {
  const response = await fetch(`${base}${path}`, {
    method: method || (body !== undefined ? 'POST' : 'GET'),
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail || data?.error?.message || data?.message
    throw new Error(
      Array.isArray(detail)
        ? detail.map((v: Row) => `${v.loc?.slice(1).join('.')}: ${v.msg}`).join('; ')
        : typeof detail === 'string'
          ? detail
          : `Request failed (${response.status}). Please retry.`
    )
  }
  return data
}

export async function api(
  path: string,
  token: string,
  body?: unknown,
  method?: 'PUT' | 'PATCH' | 'DELETE' | 'POST'
): Promise<any> {
  return request(path, token, body, method)
}

/**
 * Typed variant for fixed paths. The path is the short form used by the
 * screens, and the response and body types come from the generated schema,
 * so a backend contract change fails the TypeScript build instead of a
 * runtime request. Parameterised paths still use `api`.
 */
export async function apiOp<S extends ShortPath, M extends ApiMethod>(
  path: S,
  method: M,
  token: string,
  body?: ApiBody<FullPath<S>, M>
): Promise<ApiResponse<FullPath<S>, M>> {
  return request(path, token, body, method.toUpperCase() as Uppercase<M>)
}

export async function download(path: string, token: string, filename: string) {
  const response = await fetch(`${base}${path}`, { headers: { Authorization: `Bearer ${token}` } })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(data?.detail || data?.error?.message || 'Download failed.')
  }
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
// Display only. The server is authoritative for every amount.
const MINOR_UNITS: Record<string, number> = {
  USD: 2,
  ZAR: 2,
  AUD: 2,
  AED: 2,
  JPY: 0,
  ZWG: 2,
}

export function money(value: string | number | null | undefined, currency = 'USD') {
  const safeCurrency = currency in MINOR_UNITS ? currency : 'USD'
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: safeCurrency,
    }).format(Number(value || 0))
  } catch {
    return `${safeCurrency} ${Number(value || 0).toFixed(2)}`
  }
}

export function minorToMajor(minor: number | string | null | undefined, currency = 'USD') {
  const exponent = MINOR_UNITS[currency] ?? 2
  return Number(minor || 0) / 10 ** exponent
}
