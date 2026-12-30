import type { TimeSignature } from '../../api/noteSigns.ts'
import styles from './NoteBox.module.css'
import { timeSignatureOf, timeSignatureText } from './timeSignatureText.ts'

const MAXIMUM_TIME_LENGTH = 8

/** The time signature from the note's bar to the next change, in every part. */
export function TimeSignatureField({
  time,
  onChange,
}: {
  time: TimeSignature | null
  onChange: (time: TimeSignature) => void
}) {
  const shownTime = timeSignatureText(time)

  function changeTime(field: HTMLInputElement): void {
    const typed = timeSignatureOf(field.value)
    // Anything but a time signature leaves the bar as it is, and the field says so.
    if (typed === null || timeSignatureText(typed) === shownTime) {
      field.value = shownTime
      return
    }
    onChange(typed)
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        event.currentTarget.querySelector<HTMLInputElement>('input')?.blur()
      }}
    >
      <label className={styles.editHint}>
        Time signature from this bar (3/4){' '}
        <input
          type="text"
          // A new time from the server replaces what was typed.
          key={shownTime}
          defaultValue={shownTime}
          maxLength={MAXIMUM_TIME_LENGTH}
          onBlur={(event) => changeTime(event.currentTarget)}
        />
      </label>
    </form>
  )
}
