import type { Dynamic } from '../../api/noteShapes.ts'
import styles from './NoteBox.module.css'

/** From very soft to very loud, then the sudden accents. */
const DYNAMICS: readonly Dynamic[] = [
  'ppp',
  'pp',
  'p',
  'mp',
  'mf',
  'f',
  'ff',
  'fff',
  'sf',
  'sfz',
  'fp',
]

type DynamicSelectProps = {
  chosen: Dynamic | null
  onChange: (dynamic: Dynamic | null) => void
}

/** The dynamic that starts at the note, or none. */
export function DynamicSelect({ chosen, onChange }: DynamicSelectProps) {
  return (
    <label className={styles.editHint}>
      Dynamic{' '}
      <select
        value={chosen ?? ''}
        onChange={(event) => {
          const picked = DYNAMICS.find((dynamic) => dynamic === event.currentTarget.value)
          // A focused list would keep the note keys to itself.
          event.currentTarget.blur()
          onChange(picked ?? null)
        }}
      >
        <option value="">none</option>
        {DYNAMICS.map((dynamic) => (
          <option key={dynamic} value={dynamic}>
            {dynamic}
          </option>
        ))}
      </select>
    </label>
  )
}
