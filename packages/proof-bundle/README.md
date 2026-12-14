# Proof bundle verifier

A dependency-free verifier for MineAssure proof bundles, version 1.0. It imports nothing from the MineAssure application. The same `verify.js` runs in Node and in a browser, using only platform primitives, WebCrypto for SHA-256 and ES256.

The specification is `docs/proof-bundle.md`. The JSON schema is `schema.json`.

## Verify one bundle

```powershell
node verify.js ..\..\packages\proof-bundle\vectors\01-valid-golden.json --jwks trusted.json
```

The JWKS is the verifier's trust input. The key inside the bundle is for discovery only and is never trusted.

Options.

- `--now <ISO timestamp>` checks freshness at a stated time instead of the current clock.
- `--max-age <seconds>` sets the accepted checkpoint age, default 300.

Exit 0 prints the verified result as JSON. Exit 1 prints a failure code and message.

## Run the conformance vectors

```powershell
node verify.js --vectors vectors
node verify.js --self-check
```

Each vector states what it is and the expected outcome, either `valid` or a failure code. `--self-check` fails if the claim ids in `claims.js` drift from `schema.json`. A third party writing their own verifier can use these vectors to test it, which is the point of publishing them.

## Browser

Serve this directory over HTTP, for example `python -m http.server` from here, and open `index.html`. ES modules do not load from `file://`. The page verifies locally and uploads nothing.

## What the verifier proves

- The displayed payload is exactly the signed payload.
- The decision leaf is included in the signed Merkle checkpoint under the RFC 9162 algorithms.
- The checkpoint is fresh, within the accepted age.
- The signing key is trusted and not revoked in the supplied JWKS.
- The amounts conserve, supported plus unverified plus variance equals invoiced, and the approval does not exceed the supported amount or coexist with an unverified one.

## What it does not prove

That the evidence is true, that the approver held the claimed role or authority, that the contract was legally effective, or that the signing key belongs to the person named. Those require external attestation. The verifier repeats this list in every successful result so a reader cannot mistake it for a certificate of truth.
