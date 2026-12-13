# RFC subject fit map for MineAssure

Date 2026-12-13. Owner Nexus Agronomics. Status, first standards slice implemented and verified locally. Source, the RFC Editor subject index at https://www.rfc-editor.org/subjects/, fetched and filtered on 2026-12-13, plus the individual subject pages named below. Every RFC number cited here was read from those pages, not from memory.

## Verdict

The index is a catalogue of Internet primitives, not a shopping list. Most of its 638 subject entries describe protocols MineAssure will never speak (RTP, SDP, DHCPv6, IPsec). The subjects that fit are the ones where MineAssure already has a trust boundary that currently fails silently. Six of those were adopted in this change because each one turns an unverifiable claim into a checkable artifact. The highest remaining value is production identity (OAuth, JWT, X.509), which is blocked on a customer identity provider and therefore remains a release gate rather than code written blind.

The triage rule was three questions. Does the system already do this thing (then align, do not rebuild). Is there an external counterparty who must verify the output (then an open standard beats a private format). Is there a trust boundary that fails silently (then adopt now, because silence is the failure mode).

## Subject areas ranked

Counts are from the index as fetched, to show which areas were actually consulted.

| Subject | RFCs in index | Fit for MineAssure | Verdict |
| --- | --- | --- | --- |
| JSON | 84 | Canonical hashing, bundle serialization | **Adopted** RFC 8785 |
| HTTP APIs | 6 | One error envelope for every failure path | **Adopted** RFC 9457 |
| HTTP | 230 | Download integrity, conditional and cached responses | **Adopted** RFC 9530 |
| JOSE | 17 | Portable signatures and published keys | **Adopted** RFC 7515, 7518, 7517, 7638 |
| certificate transparency | 3 | Tamper-evident append-only audit log | **Adopted** RFC 9162 Merkle algorithms |
| UUID | 5 | Index locality and time-sortable ids | **Adopted** RFC 9562 |
| OAuth | 57 | Production identity and delegated access | Next, blocked on IdP |
| JWT | 21 | Access-token profile, selective disclosure | Next |
| federated authentication | 11 | Customer SSO | Next, blocked on IdP |
| HTTP authentication | 7 | Bearer and proof-of-possession | Next |
| X.509 | 144 | Signer certificates, long-term validation | Next |
| password hashing | 5 | Argon2id instead of bcrypt | Next |
| syslog | 14 | Signed audit export to a customer SIEM | Later |
| COSE and CBOR | 24 and 43 | Device-signed telemetry, portable receipts | Later, no device source yet |
| hash-based signatures | 11 | Long-lived offline evidence signatures | Later |
| ACME | 14 | Certificate lifecycle for the host | Rejected for the app, host owns it |
| GeoJSON | 2 | Spatial mine data | Rejected, no spatial data |
| JSONPath | 3 | Query language | Rejected, no query surface |
| XML signatures | 10 | Nothing is XML | Rejected |
| HTTP/2 and HTTP/3 | 7 and 5 | Transport is the host's job | Rejected |

## Adopted in this change

### JSON, RFC 8785 (JSON Canonicalization Scheme)

The problem was not JSON parsing but the claim that a stored hash can be reproduced. The old encoder used Python's `json.dumps` with `sort_keys=True` and `default=str`. That is not a standard form. Python sorts object keys by Unicode code point while ECMAScript and every JCS library sort by UTF-16 code unit, so documents with non-BMP keys hash differently across languages. Floats were rendered by `repr`, which differs from the ECMAScript number algorithm at the 1e21 and 1e-6 boundaries. `default=str` turned a Decimal or a datetime into lossy text without telling anyone.

`apps/api/app/jcs.py` now implements RFC 8785 over the I-JSON subset, and rejects NaN, Infinity, lone surrogates, non-string keys and integers that do not round-trip through a double. Rejecting is safer than coercing, because a coerced value still hashes, and a hash that silently covers different data is worse than no hash. The conformance test uses Table 1 from Appendix B of the RFC, 24 bit-pattern vectors including minus zero, subnormals, the 1e21 and 1e-6 boundaries and round-to-even, plus the section 3.2.2 object example and a UTF-16 key-order case.

`app/attestation.py` now hashes with JCS. The legacy encoder is retained as `legacy_canonical_payload`, and `classify_attestation` reports whether a stored hash is `jcs` or `legacy`, so records written before this change remain verifiable and are not relabelled. The browser message for client-signed approvals already used sorted-key compact JSON, which is identical to JCS for its ASCII keys and string or integer values, so the web client did not need to change.

### HTTP APIs, RFC 9457 (Problem Details)

Every error path now returns `application/problem+json` with `type`, `title`, `status`, `detail`, `instance` and the extension members `code`, `request_id` and optional `errors`. `apps/api/app/problem_details.py` builds it, and `main.py` uses it for HTTP exceptions, validation errors, integrity conflicts and the 413 and 429 middleware responses.

Why it matters, `instance` ties a user-visible error to the request path in the server log, and the media type lets a client branch on the error shape instead of parsing English. The legacy `detail` and `error` members are kept because the existing web client reads them, so this is an alignment, not a breaking change.

### HTTP, RFC 9530 (Digest Fields)

CSV exports, dispute bundles, reconciliation reports, imported source, processed and error files, and templates now carry `Content-Digest` and `Repr-Digest` with `sha-256`. A recipient can verify the bytes without trusting a filename or a separate header. The existing `X-Artifact-SHA256` header was a hex string that only this codebase understood. RFC 9530 is the structured-field form a generic HTTP client can parse.

### JOSE, RFC 7515, RFC 7518, RFC 7517 and RFC 7638

The existing approval signature is a bare DER ECDSA value in base64, verifiable only by this codebase. `apps/api/app/jws.py` adds compact ES256 JWS, EC public JWK export and the RFC 7638 thumbprint as a key id. `GET /signing/keys/{user_id}/jwks` publishes active P-256 keys for a user as a JWK Set.

The immediate use is the signed audit checkpoint below. The larger value is that an external auditor can verify a MineAssure signature with any JOSE library and can match the signing key by `kid` without a shared registry. This is still server-side custody for the stored signing keys. JOSE makes verification portable, not custody stronger.

### Certificate transparency, RFC 9162 (Merkle tree algorithms)

The audit table was append-only by convention and database grants. A row edited or deleted by an operator left no trace in a list. `apps/api/app/merkle.py` implements the RFC 9162 tree hash, inclusion proof generation and verification, and consistency proof generation and verification, transcribed from sections 2.1.3 and 2.1.4 of the RFC.

`/api/v1/audit/checkpoint` now returns the tenant and site audit root, `/audit/inclusion-proof` proves one event is a leaf of a pinned tree, `/audit/consistency-proof` proves an older tree is a prefix of a newer one, and `POST /audit/checkpoint` signs the statement as an ES256 JWS and appends the checkpoint to the audit log itself. The leaf bytes are RFC 8785 JSON, so the whole chain is reproducible with two standard algorithms and no MineAssure code.

What this does and does not prove. It detects insertion, deletion, reordering and edits below a pinned root, provided the pinned signed root was retained outside the database. It does not prove that the server was honest at signing time, because the signing key lives on the server. It is tamper-evidence against later change, not an independent timestamp.

### UUID, RFC 9562 (UUIDv7)

`app/ids.py` generates version 7 UUIDs with the millisecond timestamp in the high bits, a monotonic 12-bit counter inside the same millisecond, and the RFC variant bits. `models._uuid` uses it for every new primary key. The mechanism is index locality. A UUIDv4 primary key scatters inserts across the whole B-tree, while a time-ordered id appends near the end, keeping pages dense and range scans time-ordered. Ids are opaque strings in the schema, so no migration is needed and old v4 ids stay valid.

## Next, ranked

1. **OAuth, JWT and federated authentication.** Production identity is the top release gate in the threat model, and it is the only subject where the index offers a complete answer suite, RFC 6749 for the framework, RFC 7636 for PKCE, RFC 8414 for server metadata, RFC 9068 for access-token profile, RFC 9728 for resource metadata, RFC 9449 for DPoP and RFC 8705 for mutual TLS. It is not implemented now because there is no customer identity provider to test against, and unverified auth code would be worse than the documented development login.
2. **X.509 and timestamping.** RFC 9921 in the COSE subject already points at RFC 3161 timestamp tokens. A TSA timestamp over the approval hash is the correct fix for the reproducibility flaw that the approval attestation currently includes `created_at` in the hashed payload without storing a token over it. Requires an external TSA or a local one with a published certificate.
3. **Password hashing, RFC 9106.** bcrypt is still acceptable but Argon2id is the current recommendation and the index has a dedicated password-hashing subject. It needs a dependency and a rehash-on-login migration, so it is a reviewed slice, not a drive-by change.
4. **Syslog, RFC 5424 and RFC 5848.** Signed audit export to a customer SIEM gives an external retention path for pinned roots, which is exactly what the Merkle checkpoint needs to be useful against a compromised server.
5. **COSE and CBOR, RFC 8949 and RFC 9052.** Device-signed weighbridge or telemetry evidence would arrive as COSE, not JSON. No such source exists in the pilot, so implementing it now would be speculative.
6. **HTTP message signatures, RFC 9421.** The right profile for signed webhook ingestion if operational sources start pushing evidence.
7. **JSON Patch, RFC 6902.** Contract revision history is stored as whole versions. A patch representation would make review diffs exact, but only after the generated client exists.

## Already present, do not rebuild

- RFC 4180 CSV import and export, including formula-prefix neutralization for spreadsheet safety.
- RFC 7519 and RFC 7518 JWT session tokens, HS256, via the `jose` dependency.
- RFC 6585 status 429 for the rate limiter, now in problem-details form.
- RFC 9110 semantics through FastAPI and Starlette, conditional and no-store caching on sensitive responses.
- RFC 7235 bearer authentication, superseded by RFC 9110, via HTTPBearer.

## Rejected, with reasons

1. **CBOR and COSE now.** Two binary serialization families with no binary counterparty in the pilot would add parsers without a trust boundary to protect. Reconsider when a device produces COSE-signed evidence.
2. **Hash-based signatures (LMS, XMSS).** These solve long-lived firmware and archive signing where a quantum break matters over decades. A pilot approval signature is not that.
3. **XML signatures.** No XML document is produced or consumed.
4. **ACME.** The application is not a certificate authority and does not issue certificates. The deployment host owns certificate lifecycle.
5. **HTTP/2 and HTTP/3 specifics.** The API does not manage its own transport. Host and proxy configuration owns that, and the security review should check it there.
6. **GeoJSON and JSONPath.** No spatial data and no query language are exposed.
7. **Wholesale OAuth implementation without a provider.** Adopting the RFCs is right, writing an authorization server is not. MineAssure should be a resource server and OIDC client, and the customer's IdP is the authority.

## What changed in the code

- `apps/api/app/jcs.py`, RFC 8785 canonicalization with rejection of non-I-JSON input.
- `apps/api/app/merkle.py`, RFC 9162 tree hash, inclusion and consistency proofs and their verifiers.
- `apps/api/app/jws.py`, ES256 compact JWS, EC JWK export and RFC 7638 thumbprints.
- `apps/api/app/ids.py`, UUIDv7 with monotonic same-millisecond ordering.
- `apps/api/app/problem_details.py`, RFC 9457 error envelope.
- `apps/api/app/http_digest.py`, RFC 9530 digest headers.
- `apps/api/app/services/audit_log.py` and `apps/api/app/routers/audit_log.py`, Merkle checkpoints and proofs over the audit events.
- `apps/api/app/attestation.py`, JCS hashing with legacy classification.
- `apps/api/app/routers/signing.py`, JWKS publication.
- `apps/api/app/main.py`, problem-details integration and the audit-log router.
- `apps/api/app/routers/persistence.py`, `ingestion.py`, `outcomes.py`, `disputes.py`, digest headers and JCS for the client signing message.
- `apps/api/app/models.py`, UUIDv7 primary-key default.
- Tests, `test_jcs.py`, `test_merkle.py`, `test_jws.py`, `test_ids.py`, `test_audit_log.py`, `test_problem_details.py`.

## Evidence

| Check (2026-12-13, reproduced this session) | Result |
| --- | --- |
| `pytest -q` against project-local PostgreSQL 16 on port 55432 | **342 passed**, 43.10 s, one upstream Starlette/httpx deprecation warning. |
| New standards tests | 151 of the 342, including RFC 8785 Table 1 and exhaustive Merkle proofs for tree sizes 1 to 64 and consistency pairs up to 33. |
| `ruff check app tests` and `ruff format --check app tests` | Clean, 63 files formatted. |

Not established by this change. No external TSA, no production identity provider, no customer data, no independent review. The signed checkpoint is verifiable only against a root retained outside the server, and no customer has retained one yet.
