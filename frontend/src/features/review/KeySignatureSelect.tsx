import { keySignatureText, MAXIMUM_ACCIDENTALS } from '../../lib/keySignatureText.ts'
import styles from './NoteBox.module.css'

const ALL_KEYS = Array.from(
  { length: 2 * MAXIMUM_ACCIDENTALS + 1 },
  (_, index) => index - MAXIMUM_ACCIDENTALS,
)
/** The value while no key is written yet. */
const NOT_WRITTEN = ''

/** The key from the note's bar on, as its part writes it. */
export function KeySignatureSelect({
  fifths,
  onChange,
}: {
  fifths: number | null
  onChange: (fifths: number) => void
}) {
  return (
    <label className={styles.editHint}>
      Key signature from this bar{' '}
      <select
        value={fifths ?? NOT_WRITTEN}
        onChange={(event) => {
          // A focused list would keep the note keys to itself.
          event.currentTarget.blur()
          onChange(Number(event.currentTarget.value))
        }}
      >
        {fifths === null && (
          <option value={NOT_WRITTEN} disabled>
            none written
          </option>
        )}
        {ALL_KEYS.map((key) => (
          <option key={key} value={key}>
            {keySignatureText(key)}
          </option>
        ))}
      </select>
    </label>
  )
}
