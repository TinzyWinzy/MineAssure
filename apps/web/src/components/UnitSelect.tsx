import { unitLabel, units } from '../units'

export function UnitSelect({
  name = 'unit',
  defaultValue = 'hour',
}: {
  name?: string
  defaultValue?: string
}) {
  return (
    <select name={name} defaultValue={defaultValue} aria-label="Unit of measure">
      {units.map((unit) => (
        <option key={unit} value={unit}>
          {unitLabel(unit, 2)}
        </option>
      ))}
    </select>
  )
}
