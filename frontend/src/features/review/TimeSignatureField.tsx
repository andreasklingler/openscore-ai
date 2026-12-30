import type { TimeSignature } from '../../api/noteSigns.ts'
import styles from './NoteBox.module.css'
import { parseTimeSignature, timeSignatureText } from './timeSignatureText.ts'

const MAXIMUM_TYPED_LENGTH = 8

/** The time signature from the note's bar to the next one written there, in every part. */
export function TimeSignatureField({
  timeSignature,
  onChange,
}: {
  timeSignature: TimeSignature | null
  onChange: (timeSignature: TimeSignature) => void
}) {
  const shownText = timeSignatureText(timeSignature)

  function changeTimeSignature(field: HTMLInputElement): void {
    const typed = parseTimeSignature(field.value)
    // Anything but a time signature leaves the bar as it is, and the field goes back.
    if (typed === null || timeSignatureText(typed) === shownText) {
      field.value = shownText
      return
    }
    onChange(typed)
  }

  // Enter sends the shown time too: another part may still have a different one.
  function confirmShownTime(field: HTMLInputElement): void {
    const typed = parseTimeSignature(field.value)
    if (typed !== null && timeSignatureText(typed) === shownText) {
      onChange(typed)
    }
    field.blur()
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        const field = event.currentTarget.querySelector<HTMLInputElement>('input')
        if (field !== null) {
          confirmShownTime(field)
        }
      }}
    >
      <label className={styles.editHint}>
        Time signature from this bar (3/4){' '}
        <input
          type="text"
          // A new time from the server replaces what was typed.
          key={shownText}
          defaultValue={shownText}
          maxLength={MAXIMUM_TYPED_LENGTH}
          onBlur={(event) => changeTimeSignature(event.currentTarget)}
        />
      </label>
    </form>
  )
}
