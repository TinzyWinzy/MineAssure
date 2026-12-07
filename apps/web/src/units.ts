export const units = ['hour', 'tonne', 'metre'] as const

export type Unit = (typeof units)[number]

export function unitLabel(unit: string | null | undefined, quantity?: number) {
  const value = unit || 'hour'
  if (value === 'hour') return quantity === 1 ? 'hour' : 'hours'
  if (value === 'tonne') return quantity === 1 ? 'tonne' : 'tonnes'
  if (value === 'metre') return quantity === 1 ? 'metre' : 'metres'
  return value
}
