# ADR-006 RFC standards alignment for evidence, signatures and audit

Date 2026-12-13. Status accepted. Owner Nexus Agronomics. Scope attestation, signing, audit log, API error envelope, downloads and primary keys. Research record at docs/research/rfc-subject-fit-map.md.

## Context

Several claims in the pilot were verifiable only with MineAssure's own code. Attestation hashes used a bespoke JSON encoding. Approval signatures were bare DER values. Audit rows were append-only by grant, not by proof. Downloads identified content only by a private header. The RFC Editor subject index was reviewed to find where an Internet standard already defines the mechanism, and the rule was to adopt only where a trust boundary or an external verifier exists.

## Decision

Adopt six standards in one slice and defer identity standards until a customer identity provider exists.

### Adopted

1. **RFC 8785 JSON Canonicalization Scheme.** Hashing and client signing messages use JCS. Non-I-JSON input is rejected rather than coerced. Legacy hashes remain verifiable through a classifier, not by relabelling.
2. **RFC 9457 Problem Details.** Every error path returns problem+json with type, title, status, detail and instance, retaining the legacy detail and error members for the existing client.
3. **RFC 9530 Digest Fields.** Every file and export download carries Content-Digest and Repr-Digest with sha-256.
4. **RFC 7515, 7518, 7517 and 7638.** Checkpoints are ES256 compact JWS, public keys are EC JWKs with RFC 7638 thumbprint key ids, and a JWKS endpoint publishes them per user.
5. **RFC 9162 Merkle tree algorithms.** The audit log gains checkpoints, inclusion proofs and consistency proofs. A checkpoint can be signed and appended to the log as an audit event.
6. **RFC 9562 UUIDv7.** New primary keys are time-ordered with a monotonic same-millisecond counter.

### Rejected

1. **OAuth and OIDC implementation without a provider.** Writing an authorization server would be unverified auth code. MineAssure should be a client and resource server against the customer's IdP. Recorded as the top next item, not silently implemented.
2. **CBOR and COSE.** No binary device source exists in the pilot.
3. **XML signatures and ACME.** No XML payload, and the application is not a certificate authority.
4. **TLS and HTTP version specifics inside the app.** The host and proxy own transport. The security review owns checking them there.

## Consequences

- The audit log is now provable against a pinned signed root, but only if a customer retains that root outside the server. No customer has yet.
- The signed checkpoint uses server-held signing keys. JOSE makes the signature portable, not the custody stronger. Non-repudiation still needs user-held keys or an external signing service.
- Approval attestations written after this change use JCS. Earlier hashes classify as legacy and remain verifiable.
- The dispute bundle keeps its 1.0 canonical hash because recipients may already verify it. A versioned 1.1 migration is a follow-up, not a silent change.
- Primary keys are UUIDv7 going forward. Existing UUIDv4 rows remain valid because the column is an opaque string.

## Follow-ups

1. OIDC integration with PKCE against the first customer IdP, plus the RFC 9068 token profile.
2. RFC 3161 timestamp tokens over approval hashes from an external TSA, fixing the created_at-in-hash reproducibility gap.
3. Argon2id password hashing with rehash on login.
4. Signed syslog export so a customer SIEM can retain checkpoints.
5. Version the dispute bundle hash to JCS as 1.1 with a documented migration.
