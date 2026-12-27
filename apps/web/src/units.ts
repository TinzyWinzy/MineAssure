export const units = [
  'hour',
  'day',
  'shift',
  'tonne',
  'metre',
  'cubic_metre',
  'sample',
  'trip',
] as const

export type Unit = (typeof units)[number]

const labels: Record<string, [string, string]> = {
  hour: ['hour', 'hours'],
  day: ['day', 'days'],
  shift: ['shift', 'shifts'],
  tonne: ['tonne', 'tonnes'],
  metre: ['metre', 'metres'],
  cubic_metre: ['cubic metre', 'cubic metres'],
  sample: ['sample', 'samples'],
  trip: ['trip', 'trips'],
}

export function unitLabel(unit: string | null | undefined, quantity?: number) {
  const value = unit || 'hour'
  const pair = labels[value]
  if (!pair) return value
  return quantity === 1 ? pair[0] : pair[1]
}

export const evidenceCategories = [
  'operational_record',
  'shift_record',
  'equipment_hours',
  'drill_log',
  'sample_dispatch',
  'weighbridge_ticket',
  'timesheet',
  'dispatch_extract',
  'production_record',
  'activity_log',
  'finance_record',
] as const
