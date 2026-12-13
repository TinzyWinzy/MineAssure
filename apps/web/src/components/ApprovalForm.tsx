import { apiOp } from '../api'
import type { Row } from '../api'
import {
  canonicalMessage,
  generateSigningKey,
  getSigningKey,
  getStoredSpki,
  signPayload,
} from '../crypto'
import type { Props } from '../hooks'
import { Field } from '../views'

export function ApprovalForm(p: Props & { run: Row; result: Row }) {
  return (
    <form
      className="approval-form"
      onSubmit={async (e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        const fields = {
          run_id: p.run.id,
          invoice_line_id: p.result.invoice_line_id,
          decision: 'approved' as const,
          amount: String(f.get('amount')),
          reason: String(f.get('reason')),
          run_version: p.run.version || 1,
        }
        await p.act(async () => {
          let signature: string | undefined
          let spki: string | undefined
          try {
            if (p.userId && typeof crypto !== 'undefined' && crypto.subtle) {
              let key = await getSigningKey(p.userId)
              if (!key) {
                const kp = await generateSigningKey(p.userId)
                key = kp.privateKey
                spki = kp.spkiB64
              } else {
                spki = getStoredSpki(p.userId) || undefined
              }
              if (key && spki)
                signature = await signPayload(
                  key,
                  canonicalMessage(fields as Record<string, string | number>)
                )
            }
          } catch {
            signature = undefined
            spki = undefined
          }
          await apiOp('/approvals', 'post', p.token, {
            ...fields,
            client_signature: signature,
            client_public_key_spki: spki,
          })
        }, 'Finance approval recorded with an immutable decision snapshot.')
      }}
    >
      <Field label="Approve amount (USD)">
        <input
          name="amount"
          type="number"
          min="0.01"
          step="0.01"
          max={p.result.supported_amount}
          defaultValue={Number(p.result.supported_amount).toFixed(2)}
          required
        />
      </Field>
      <Field label="Decision reason">
        <input name="reason" required placeholder="Record your review rationale" maxLength={2000} />
      </Field>
      <button
        className="primary"
        disabled={p.busy || Number(p.result.supported_amount) <= 0 || Boolean(p.result.decision)}
      >
        Approve eligible costs
      </button>
    </form>
  )
}
