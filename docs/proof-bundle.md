# Proof bundle specification, version 1.0

Date 2026-12-14. Owner Nexus Agronomics. Status, specification implemented with conformance vectors. Reference verifier at `packages/proof-bundle/verify.js`, schema at `packages/proof-bundle/schema.json`, generator at `apps/api/app/proof_bundle.py`.

## Purpose

An export CSV tells a finance team what was approved. It does not let anyone outside MineAssure check that the number was not altered on the way out or after the fact. A proof bundle is a portable artifact that does. It freezes one assurance decision with the inputs behind it and proves the decision is in a signed append-only log, so an auditor, lender or opposing contractor can verify the approved amount without trusting our database or importing our code.

## Bundle structure

The bundle is JSON with these top level members.

| Member | Content |
| --- | --- |
| `bundle_version` | `1.0` |
| `signer` | The signing public key as a JWK and its RFC 7638 thumbprint `kid`. Discovery only, never trusted by a verifier |
| `payload` | The assurance facts, described below |
| `signature` | Compact ES256 JWS over the RFC 8785 canonical bytes of `payload` |
| `proof` | A signed checkpoint and a Merkle inclusion path |

The payload carries the frozen records.

- `assurance`, the product, the log origin and generation time.
- `invoice`, the invoice and its line, quantity, unit, rate and reference.
- `contract`, the contract and the exact approved version and rate line that was effective.
- `evidence`, the verified quantity and the attested work records with their attester.
- `calculation`, invoiced, supported, unverified, quantified variance and approved amounts, the findings and the rule set version.
- `decision`, the approval id, the decision, amount, reason, approver, run and version, time, attestation hash, and the authorization context when it was recorded at decision time.

All money and quantities are decimal strings. A JSON number is a double and must not carry financial values.

The proof carries `checkpoint`, a compact ES256 JWS over the checkpoint statement, `leaf`, the base64url RFC 8785 bytes of the decision audit event, `leaf_index` and `audit_path`, the Merkle inclusion path.

The checkpoint statement is the same shape used by the audit log endpoint.

```json
{
  "origin": "mineassure/audit/org-demo/site-1",
  "tree_size": 9,
  "root_hash": "base64url SHA-256 root",
  "hash_alg": "SHA-256",
  "leaf_alg": "RFC9162-SHA256",
  "leaf_encoding": "RFC8785",
  "timestamp": "2026-12-14T09:00:00.000Z"
}
```

## Cryptographic operations

1. **Canonicalization, RFC 8785.** Every signed or hashed object is serialized with JCS. Object keys sort by UTF-16 code unit, numbers use the ECMAScript algorithm and unsupported types are rejected rather than coerced.
2. **Payload signature, RFC 7515 and 7518.** ES256, ECDSA P-256 with SHA-256, compact serialization, `kid` in the header. The JWS signature input is `header.payload` in base64url.
3. **Audit leaves, RFC 9162.** Each audit event is JCS JSON. The leaf hash is `SHA-256(0x00 || leaf)`, an interior node is `SHA-256(0x01 || left || right)`, and the tree hash follows the RFC 9162 split at the largest power of two below the size.
4. **Checkpoint.** The statement is JCS JSON and signed as a second ES256 JWS. Its `root_hash` and `tree_size` are the values a verifier must use, not any copy outside the signature.

## Verification procedure

A verifier must perform these steps in order and stop on the first failure.

1. `bundle_version` is `1.0`.
2. Verify `signature` with a key from the trusted JWKS, matched by `kid`. Fail `KEY_UNKNOWN` if absent, `KEY_REVOKED` if the JWKS entry has a `revoked_at`, `SIGNATURE_INVALID` if the signature fails.
3. Canonicalize the decoded JWS payload and the `payload` member. They must be equal. Fail `PAYLOAD_MISMATCH`.
4. Verify `proof.checkpoint` the same way.
5. Verify inclusion of `proof.leaf` at `proof.leaf_index` against the checkpoint `tree_size` and `root_hash`. Fail `INCLUSION_INVALID`.
6. Decode the proven leaf as JSON. If `decision.authorization.source_event_id` is present it must equal the leaf id, and a leaf `new_value.approval_id` must equal the decision's approval id. Fail `AUTHORIZATION_SOURCE_MISMATCH`.
7. Check `relied_on` is present exactly when `matching_grants` is non-empty, and that `relied_on.grant_id` is one of them. Fail `AUTHORIZATION_INVALID`.
8. Check the checkpoint timestamp against the verifier's clock and maximum age, default 300 seconds. Fail `CHECKPOINT_STALE`.
9. Parse every amount as an exact decimal with at most six fractional digits. Require `supported + unverified + variance == invoiced`, `approved <= supported`, and reject an approval while `unverified > 0`. Fail `CONSERVATION_INVALID`, `APPROVAL_EXCEEDS_SUPPORTED` or `APPROVAL_WITH_UNVERIFIED`.
10. If the decision is an approval, its amount must equal the approved amount in the calculation. Fail `DECISION_MISMATCH`.

## Version negotiation

The bundle version is an envelope field outside the signed payload. A verifier accepts only versions it implements, currently exactly `1.0`, and refuses anything else with `VERSION_UNSUPPORTED` before parsing further. There is no minor-version negotiation and no best-effort parsing of a future version. A new version is a new contract with its own vectors, and an old verifier must refuse it cleanly.

## The claim set

A verifier reports what it proved and what it did not as stable claim ids, not prose. The ids are defined once in `packages/proof-bundle/claims.js` and enumerated in `schema.json` under `$defs.claimSet`. `node verify.js --self-check` fails if the two drift, so the verifier, the specification and a third-party implementation read from one list.

Proved on success, `payload-signature`, `decision-in-log`, `authorization-bound`, `checkpoint-fresh`, `amounts-conserve`, `approval-bounded`.

Never proved by this bundle, `evidence-truth`, `role-truth`, `contract-legality`, `key-ownership`.

Success returns the approved amount, the checks performed and an explicit list of what was not proven.

## Trust boundary

The bundle proves that the payload was signed by the holder of a trusted key and that the decision is in the signed log. It does not prove the following, and a verifier must say so.

- That the evidence is true or was independently attested in reality.
- That the recorded authorization role was true or was checked against an independent identity provider. The role is carried from the signed audit event when the server recorded it, and an approval from before that record reports `authorization.included` as false. The bundle makes the claim tamper-evident, it does not make it independently true.
- That the contract was legally effective.
- That the signing key belongs to the person or organisation named.

Trust enters through the JWKS the verifier supplies. A bundle that carries its own trusted key would prove nothing, which is why `signer` is discovery only.

Revocation is expressed by a `revoked_at` member on a JWKS key. Its presence rejects the key. The JWKS must reflect the verifier's current trust state, and historical verification at a past time is not supported in version 1.0.

## Emitting a bundle

`GET /api/v1/approvals/{approval_id}/proof-bundle` returns a bundle for one recorded decision, scoped to the reader's organisation and site.

- The invoice, line, four-number result, findings and decision come from persisted rows.
- The contract version, rate line and attested evidence come from the frozen run snapshot, whose hash is verified before the bundle is built. A later contract revision cannot change what the bundle says was used.
- The Merkle log is the tenant and site audit history, and the leaf is the audit event that recorded the approval.
- The authorization context is copied from that signed audit event, never reconstructed from current membership.
- The payload and checkpoint are signed with the same key that signed the approval, and its public key is published at `GET /signing/keys/{user_id}/jwks`.

The endpoint refuses an untrusted run, a missing or revoked signing key, a line absent from the snapshot and a missing decision event, with 409 rather than emitting a weaker bundle.

## Authorization context

Approval decisions record the actor's role, the grant that was relied on, every grant that satisfied the requirement, their effective roles for the organisation and site, and that scope in the audit event. The bundle copies this into `decision.authorization` with the source event id. It is read from the signed event, never reconstructed from current membership, because a later role change would otherwise rewrite history.

`relied_on` names the grant relied on by `grant_id`, its role, site and scope. The total order is site scope before organisation scope, then `grant_id` ascending, so the record does not depend on database query order and the same logical decision produces the same canonical bytes. `matching_grants` keeps every grant that satisfied the requirement in that same order. `included` is true only when the record exists. For approvals made before it existed it is false, and the verifier reports that instead of implying authority. Even when it is true, the verifier's result says the role was recorded, not independently proven.

Two invariants hold. `relied_on` is present exactly when `matching_grants` is non-empty, and `relied_on.grant_id` is one of `matching_grants`. A verifier rejects a violation as `AUTHORIZATION_INVALID`.

The source event id is a pointer, and the bundle already proves the event it names is in the tree, because the decision event is the Merkle leaf. The verifier decodes that proven leaf and requires its id to equal `source_event_id`, and, when both carry one, its approval id to equal the decision's. A pointer that does not match the proven leaf fails with `AUTHORIZATION_SOURCE_MISMATCH`.

## Conformance vectors

`packages/proof-bundle/vectors` holds signed bundles with expected outcomes.

| Vector | Expected |
| --- | --- |
| `01-valid-golden` | valid |
| `02-tampered-approved-amount` | PAYLOAD_MISMATCH |
| `03-wrong-contract-version` | PAYLOAD_MISMATCH |
| `04-broken-inclusion-proof` | INCLUSION_INVALID |
| `05-revoked-signing-key` | KEY_REVOKED |
| `06-expired-checkpoint` | CHECKPOINT_STALE |
| `07-untrusted-signing-key` | KEY_UNKNOWN |
| `08-authorization-source-mismatch` | AUTHORIZATION_SOURCE_MISMATCH |
| `09-authorization-grants-without-relied-on` | AUTHORIZATION_INVALID |
| `10-authorization-relied-on-not-listed` | AUTHORIZATION_INVALID |
| `11-unknown-bundle-version` | VERSION_UNSUPPORTED |

Regenerate with `apps/api/.venv/Scripts/python.exe scripts/build-proof-vectors.py`. Regeneration makes a fresh signing key, so the vectors change. They are fixtures, not a trusted key.

## How to verify

```powershell
node packages/proof-bundle/verify.js --vectors packages/proof-bundle/vectors
node packages/proof-bundle/verify.js --self-check
```

The acceptance test is that a person who has never seen the MineAssure repository can take a vector, run the verifier, confirm the approved amount and observe each tampering mode fail with its code.

## Not included in version 1.0

- Independent validation of the recorded authorization role against an external identity provider.
- Historical key status at the checkpoint time.
- A registry or governance body for the format. It is a specification candidate, not a standard.
