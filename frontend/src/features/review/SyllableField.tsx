import styles from './NoteBox.module.css'

export const SYLLABLE_FIELD_ATTRIBUTE = 'data-syllable-field'

const MAXIMUM_SYLLABLE_LENGTH = 50

/** Enter or leaving the field saves; hyphens join the syllable to its word. */
export function SyllableField({
  label,
  syllable,
  onChange,
}: {
  label: string
  syllable: string
  onChange: (syllable: string) => void
}) {
  return (
    <form
      className={styles.editHint}
      onSubmit={(event) => {
        event.preventDefault()
        // Leaving the field saves and gives the keys back to the note.
        event.currentTarget.querySelector('input')?.blur()
      }}
    >
      <label>
        {label}{' '}
        <input
          {...{ [SYLLABLE_FIELD_ATTRIBUTE]: true }}
          // A new syllable from the server replaces what was typed.
          key={syllable}
          defaultValue={syllable}
          maxLength={MAXIMUM_SYLLABLE_LENGTH}
          onBlur={(event) => onChange(event.currentTarget.value.trim())}
        />
      </label>
    </form>
  )
}
