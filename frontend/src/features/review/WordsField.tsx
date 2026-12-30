import styles from './NoteBox.module.css'

export const WORDS_FIELD_ATTRIBUTE = 'data-words-field'

const MAXIMUM_WORDS_LENGTH = 100

/** Tempo or other words at the note. Enter or leaving the field saves; empty removes them. */
export function WordsField({
  words,
  onChange,
}: {
  words: string
  onChange: (words: string) => void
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
        Words (Alt+Shift+T){' '}
        <input
          {...{ [WORDS_FIELD_ATTRIBUTE]: true }}
          // New words from the server replace what was typed.
          key={words}
          defaultValue={words}
          maxLength={MAXIMUM_WORDS_LENGTH}
          onBlur={(event) => onChange(event.currentTarget.value.trim())}
        />
      </label>
    </form>
  )
}
