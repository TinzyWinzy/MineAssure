/**
 * Portable verifier for MineAssure proof bundles, version 1.0.
 *
 * No dependencies, no imports from the MineAssure application, and the
 * same file runs in a browser and in Node. Platform primitives only,
 * WebCrypto for SHA-256 and ES256, which both environments provide.
 *
 * What it proves. The payload is exactly what was signed, the decision is
 * a leaf of the signed Merkle checkpoint, the checkpoint is fresh, and the
 * approved amount is internally consistent.
 *
 * What it does not prove. That the evidence is true, that the approver had
 * the claimed role or authority, that the contract was legally effective,
 * or that the key belongs to the person named. Those need external
 * attestation, and the result says so on every success.
 *
 * CLI.  node verify.mjs <bundle.json> --jwks <jwks.json> [--now ISO]
 *       node verify.mjs --vectors <directory>
 */

import { DOES_NOT_PROVE, PROVES } from './claims.js'

export class VerificationError extends Error {
  constructor(code, message) {
    super(message)
    this.name = 'VerificationError'
    this.code = code
  }
}

export function b64urlToBytes(text) {
  if (typeof text !== 'string' || !/^[A-Za-z0-9_-]*$/.test(text)) {
    throw new VerificationError('ENCODING_INVALID', 'not base64url')
  }
  const padded = text.replace(/-/g, '+').replace(/_/g, '/') +
    '='.repeat((4 - (text.length % 4)) % 4)
  const binary = atob(padded)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
  return bytes
}

function concat(...arrays) {
  const total = arrays.reduce((sum, array) => sum + array.length, 0)
  const out = new Uint8Array(total)
  let offset = 0
  for (const array of arrays) {
    out.set(array, offset)
    offset += array.length
  }
  return out
}

function equals(a, b) {
  if (a.length !== b.length) return false
  for (let i = 0; i < a.length; i += 1) if (a[i] !== b[i]) return false
  return true
}

/** RFC 8785 canonical JSON. JavaScript is the reference language for it. */
export function canonicalize(value) {
  if (value === null) return 'null'
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new VerificationError('JSON_INVALID', 'NaN or Infinity')
    return JSON.stringify(value)
  }
  if (typeof value === 'string') return JSON.stringify(value)
  if (Array.isArray(value)) return `[${value.map(canonicalize).join(',')}]`
  if (typeof value === 'object') {
    const keys = Object.keys(value).sort()
    return `{${keys.map((key) => `${JSON.stringify(key)}:${canonicalize(value[key])}`).join(',')}}`
  }
  throw new VerificationError('JSON_INVALID', `unsupported type ${typeof value}`)
}

async function sha256(bytes) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
}

async function leafHash(data) {
  return sha256(concat(new Uint8Array([0x00]), data))
}

async function nodeHash(left, right) {
  return sha256(concat(new Uint8Array([0x01]), left, right))
}

/** RFC 9162 section 2.1.3.2 inclusion verification. */
export async function verifyInclusion(leaf, index, treeSize, path, root) {
  if (!Number.isInteger(index) || index < 0 || index >= treeSize) return false
  let fn = index
  let sn = treeSize - 1
  let r = await leafHash(leaf)
  for (const p of path) {
    if (sn === 0) return false
    if ((fn & 1) === 1 || fn === sn) {
      r = await nodeHash(p, r)
      if ((fn & 1) === 0) {
        while (fn !== 0 && (fn & 1) === 0) {
          fn >>= 1
          sn >>= 1
        }
      }
    } else {
      r = await nodeHash(r, p)
    }
    fn >>= 1
    sn >>= 1
  }
  return sn === 0 && equals(r, root)
}

/** Verify a compact ES256 JWS against a trusted JWK Set. */
export async function verifyJws(token, jwks) {
  const parts = typeof token === 'string' ? token.split('.') : []
  if (parts.length !== 3) throw new VerificationError('JWS_MALFORMED', 'expected three parts')
  const [headerB64, payloadB64, signatureB64] = parts
  let header
  try {
    header = JSON.parse(new TextDecoder().decode(b64urlToBytes(headerB64)))
  } catch {
    throw new VerificationError('JWS_MALFORMED', 'header is not JSON')
  }
  if (header.alg !== 'ES256') throw new VerificationError('ALG_UNSUPPORTED', `alg ${header.alg}`)
  const keys = (jwks && jwks.keys) || []
  const key = keys.find((candidate) => candidate.kid === header.kid)
  if (!key) throw new VerificationError('KEY_UNKNOWN', `kid ${header.kid} is not trusted`)
  if (key.revoked_at) throw new VerificationError('KEY_REVOKED', `kid ${header.kid} is revoked`)
  let publicKey
  try {
    publicKey = await crypto.subtle.importKey(
      'jwk',
      { kty: key.kty, crv: key.crv, x: key.x, y: key.y },
      { name: 'ECDSA', namedCurve: 'P-256' },
      false,
      ['verify']
    )
  } catch {
    throw new VerificationError('KEY_INVALID', `kid ${header.kid} is not a P-256 key`)
  }
  const valid = await crypto.subtle.verify(
    { name: 'ECDSA', hash: 'SHA-256' },
    publicKey,
    b64urlToBytes(signatureB64),
    new TextEncoder().encode(`${headerB64}.${payloadB64}`)
  )
  if (!valid) throw new VerificationError('SIGNATURE_INVALID', 'JWS signature did not verify')
  try {
    return JSON.parse(new TextDecoder().decode(b64urlToBytes(payloadB64)))
  } catch {
    throw new VerificationError('JWS_MALFORMED', 'payload is not JSON')
  }
}

const SCALE = 6n
const SCALE_FACTOR = 10n ** SCALE

/** Exact fixed-point parse, six decimal places, no floats. */
export function scaled(value) {
  if (typeof value !== 'string' || !/^-?\d+(\.\d+)?$/.test(value)) {
    throw new VerificationError('AMOUNT_INVALID', `not a decimal string ${value}`)
  }
  const negative = value.startsWith('-')
  const [whole, fraction = ''] = value.replace('-', '').split('.')
  if (fraction.length > Number(SCALE)) {
    throw new VerificationError('AMOUNT_INVALID', 'more than six decimal places')
  }
  const magnitude =
    BigInt(whole) * SCALE_FACTOR + BigInt((fraction + '000000').slice(0, Number(SCALE)))
  return negative ? -magnitude : magnitude
}

/**
 * Verify one proof bundle.
 * @param bundle parsed bundle object
 * @param options { jwks, now, maxCheckpointAgeSeconds }
 */
export async function verifyProofBundle(bundle, options) {
  const {
    jwks,
    now = new Date(),
    maxCheckpointAgeSeconds = 300,
  } = options || {}
  if (!bundle || typeof bundle !== 'object') {
    throw new VerificationError('BUNDLE_INVALID', 'not an object')
  }
  if (bundle.bundle_version !== '1.0') {
    throw new VerificationError('VERSION_UNSUPPORTED', `version ${bundle.bundle_version}`)
  }
  const checks = {}

  const signedPayload = await verifyJws(bundle.signature, jwks)
  checks.signature = true
  if (canonicalize(signedPayload) !== canonicalize(bundle.payload)) {
    throw new VerificationError(
      'PAYLOAD_MISMATCH',
      'the displayed payload is not the signed payload'
    )
  }

  const statement = await verifyJws(bundle.proof?.checkpoint, jwks)
  checks.checkpoint = true
  if (typeof statement.root_hash !== 'string' || !Number.isInteger(statement.tree_size)) {
    throw new VerificationError('CHECKPOINT_INVALID', 'missing root_hash or tree_size')
  }
  if (statement.tree_size < 1) {
    throw new VerificationError('CHECKPOINT_INVALID', 'empty tree')
  }

  const leafBytes = b64urlToBytes(bundle.proof.leaf)
  const included = await verifyInclusion(
    leafBytes,
    bundle.proof.leaf_index,
    statement.tree_size,
    (bundle.proof.audit_path || []).map(b64urlToBytes),
    b64urlToBytes(statement.root_hash)
  )
  if (!included) {
    throw new VerificationError(
      'INCLUSION_INVALID',
      'the decision leaf is not in the signed checkpoint'
    )
  }
  checks.inclusion = true

  // The authorization record points at an audit event. That pointer is
  // only meaningful if it names the leaf just proven, so check the binding
  // instead of trusting the id.
  let leafRecord
  try {
    leafRecord = JSON.parse(new TextDecoder().decode(leafBytes))
  } catch {
    throw new VerificationError('LEAF_INVALID', 'the proven leaf is not JSON')
  }
  const authorization = (bundle.payload.decision || {}).authorization || {}
  if (
    authorization.source_event_id &&
    leafRecord.id !== authorization.source_event_id
  ) {
    throw new VerificationError(
      'AUTHORIZATION_SOURCE_MISMATCH',
      'the authorization source event is not the proven leaf'
    )
  }
  let leafDetail = {}
  try {
    leafDetail = JSON.parse(leafRecord.new_value || '{}')
  } catch {
    leafDetail = {}
  }
  if (
    leafDetail.approval_id &&
    bundle.payload.decision?.approval_id &&
    leafDetail.approval_id !== bundle.payload.decision.approval_id
  ) {
    throw new VerificationError(
      'AUTHORIZATION_SOURCE_MISMATCH',
      'the proven leaf records a different approval'
    )
  }

  const checkpointTime = Date.parse(statement.timestamp)
  const ageSeconds = (now.getTime() - checkpointTime) / 1000
  if (
    !Number.isFinite(ageSeconds) ||
    ageSeconds > maxCheckpointAgeSeconds ||
    ageSeconds < -60
  ) {
    throw new VerificationError(
      'CHECKPOINT_STALE',
      `checkpoint age ${Math.round(ageSeconds)}s exceeds ${maxCheckpointAgeSeconds}s`
    )
  }
  checks.freshness = true

  const calculation = bundle.payload.calculation || {}
  const invoiced = scaled(calculation.invoiced_amount)
  const supported = scaled(calculation.supported_amount)
  const unverified = scaled(calculation.unverified_amount)
  const variance = scaled(calculation.quantified_variance)
  const approved = scaled(calculation.approved_amount)
  if (supported + unverified + variance !== invoiced) {
    throw new VerificationError(
      'CONSERVATION_INVALID',
      'supported plus unverified plus variance does not equal invoiced'
    )
  }
  if (approved > supported) {
    throw new VerificationError('APPROVAL_EXCEEDS_SUPPORTED', 'approved exceeds supported')
  }
  if (unverified > 0n && approved > 0n) {
    throw new VerificationError(
      'APPROVAL_WITH_UNVERIFIED',
      'an amount was approved while unverified amounts remain'
    )
  }
  const decision = bundle.payload.decision || {}
  if (decision.decision === 'approved' && scaled(decision.amount) !== approved) {
    throw new VerificationError('DECISION_MISMATCH', 'decision amount differs from calculation')
  }
  const authorizationCheck = decision.authorization || {}
  const grants = Array.isArray(authorizationCheck.matching_grants)
    ? authorizationCheck.matching_grants
    : []
  const reliedOn = authorizationCheck.relied_on
  if (Boolean(reliedOn) !== (grants.length > 0)) {
    throw new VerificationError(
      'AUTHORIZATION_INVALID',
      'relied_on must be present exactly when matching_grants is not empty'
    )
  }
  if (
    reliedOn &&
    !grants.some((grant) => grant.grant_id === reliedOn.grant_id)
  ) {
    throw new VerificationError(
      'AUTHORIZATION_INVALID',
      'relied_on is not one of the matching grants'
    )
  }
  if (
    authorizationCheck.included &&
    typeof authorizationCheck.actor_role !== 'string'
  ) {
    throw new VerificationError(
      'AUTHORIZATION_INVALID',
      'authorization is marked included but carries no role'
    )
  }
  checks.arithmetic = true

  return {
    valid: true,
    bundleVersion: bundle.bundle_version,
    approvedAmount: calculation.approved_amount,
    authorization: {
      included: Boolean(authorizationCheck.included),
      actorRole: authorizationCheck.actor_role ?? null,
      reliedOnScope: reliedOn?.scope ?? null,
      reliedOnGrant: reliedOn?.grant_id ?? null,
      sourceEventBoundToLeaf: Boolean(authorizationCheck.source_event_id),
    },
    checks,
    proves: PROVES.map((claim) => claim.id),
    doesNotProve: DOES_NOT_PROVE.map((claim) => claim.id),
  }
}

async function main() {
  const { readFile, readdir } = await import('node:fs/promises')
  const { join } = await import('node:path')
  const args = process.argv.slice(2)

  if (args[0] === '--self-check') {
    const { fileURLToPath } = await import('node:url')
    const { dirname, join } = await import('node:path')
    const schema = JSON.parse(
      await readFile(join(dirname(fileURLToPath(import.meta.url)), 'schema.json'), 'utf8')
    )
    const claimSet = schema.$defs?.claimSet || {}
    const same = (left, right) =>
      left.length === right.length && left.every((value, index) => value === right[index])
    const proves = claimSet.proves?.enum || []
    const doesNotProve = claimSet.doesNotProve?.enum || []
    const ok =
      same(proves, PROVES.map((claim) => claim.id)) &&
      same(doesNotProve, DOES_NOT_PROVE.map((claim) => claim.id))
    console.log(
      ok
        ? 'PASS claim ids match schema.json'
        : `FAIL claim ids drifted, schema proves=${proves.join(',')} doesNotProve=${doesNotProve.join(',')}`
    )
    process.exit(ok ? 0 : 1)
  }

  if (args[0] === '--vectors') {
    const directory = args[1]
    const files = (await readdir(directory)).filter((name) => name.endsWith('.json')).sort()
    let failures = 0
    for (const file of files) {
      const vector = JSON.parse(await readFile(join(directory, file), 'utf8'))
      let actual = 'valid'
      try {
        await verifyProofBundle(vector.bundle, {
          jwks: vector.jwks,
          now: new Date(vector.now),
          maxCheckpointAgeSeconds: vector.max_checkpoint_age_seconds ?? 300,
        })
      } catch (error) {
        actual = error.code || 'UNKNOWN_ERROR'
      }
      const ok = actual === vector.expected
      if (!ok) failures += 1
      console.log(`${ok ? 'PASS' : 'FAIL'} ${file} expected=${vector.expected} actual=${actual}`)
    }
    process.exit(failures ? 1 : 0)
  }

  const bundlePath = args[0]
  const jwksFlag = args.indexOf('--jwks')
  const nowFlag = args.indexOf('--now')
  const ageFlag = args.indexOf('--max-age')
  if (!bundlePath || jwksFlag < 0) {
    console.error('usage: node verify.mjs <bundle.json> --jwks <jwks.json> [--now ISO] [--max-age seconds]')
    process.exit(2)
  }
  const bundle = JSON.parse(await readFile(bundlePath, 'utf8'))
  const jwks = JSON.parse(await readFile(args[jwksFlag + 1], 'utf8'))
  const options = { jwks }
  if (nowFlag >= 0) options.now = new Date(args[nowFlag + 1])
  if (ageFlag >= 0) options.maxCheckpointAgeSeconds = Number(args[ageFlag + 1])
  try {
    const result = await verifyProofBundle(bundle, options)
    console.log(JSON.stringify(result, null, 2))
  } catch (error) {
    console.error(`${error.code || 'ERROR'} ${error.message}`)
    process.exit(1)
  }
}

if (typeof process !== 'undefined' && process.argv && process.argv[1]) {
  const { pathToFileURL } = await import('node:url')
  if (import.meta.url === pathToFileURL(process.argv[1]).href) {
    await main()
  }
}
