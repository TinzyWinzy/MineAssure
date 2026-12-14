/**
 * The claim set a verifier reports, as stable ids with plain text.
 *
 * `schema.json` enumerates the same ids under `$defs.claimSet`, and
 * `node verify.js --self-check` fails if the two drift. A third party
 * implementation should publish the same ids so results are comparable.
 */
export const PROVES = [
  {
    id: 'payload-signature',
    text: 'The displayed payload is exactly what the trusted key signed.',
  },
  {
    id: 'decision-in-log',
    text: 'The decision event is a leaf of the signed Merkle checkpoint.',
  },
  {
    id: 'authorization-bound',
    text: 'The recorded authorization names the proven decision event.',
  },
  {
    id: 'checkpoint-fresh',
    text: 'The checkpoint is within the accepted age at verification time.',
  },
  {
    id: 'amounts-conserve',
    text: 'Supported plus unverified plus variance equals invoiced.',
  },
  {
    id: 'approval-bounded',
    text: 'The approved amount does not exceed supported and does not coexist with unverified amounts.',
  },
]

export const DOES_NOT_PROVE = [
  { id: 'evidence-truth', text: 'That the underlying evidence is true.' },
  {
    id: 'role-truth',
    text: 'That the recorded authorization role was true or checked against an independent identity provider.',
  },
  {
    id: 'contract-legality',
    text: 'That the contract version was legally effective.',
  },
  {
    id: 'key-ownership',
    text: 'That the signing key belongs to the person or organisation named.',
  },
]
