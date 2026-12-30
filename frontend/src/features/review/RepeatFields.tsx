import type { RepeatSigns } from '../../api/noteSigns.ts'
import styles from './NoteBox.module.css'
import { endingNumbersOf } from './endingNumbers.ts'

const MAXIMUM_ENDING_LENGTH = 20

type RepeatFieldsProps = {
  signs: RepeatSigns
  onChange: (signs: RepeatSigns) => void
}

function RepeatTick({
  label,
  isTicked,
  onChange,
}: {
  label: string
  isTicked: boolean
  onChange: (isTicked: boolean) => void
}) {
  return (
    <label className={styles.editHint}>
      <input
        type="checkbox"
        checked={isTicked}
        onChange={(event) => {
          // A focused input would keep the note keys to itself.
          event.currentTarget.blur()
          onChange(event.currentTarget.checked)
        }}
      />{' '}
      {label}
    </label>
  )
}

/** The repeat signs of the note's bar, which hold for every part, and its ending bracket. */
export function RepeatFields({ signs, onChange }: RepeatFieldsProps) {
  const shownEnding = signs.ending_numbers.join(', ')

  function changeEnding(field: HTMLInputElement): void {
    const numbers = endingNumbersOf(field.value)
    // Anything but ending numbers leaves the bar as it is, and the field says so.
    if (numbers === null) {
      field.value = shownEnding
      return
    }
    if (numbers.join(', ') !== shownEnding) {
      onChange({ ...signs, ending_numbers: numbers })
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        event.currentTarget.querySelector<HTMLInputElement>('input[type="text"]')?.blur()
      }}
    >
      <RepeatTick
        label="Repeat starts at this bar"
        isTicked={signs.starts_repeat}
        onChange={(isTicked) => onChange({ ...signs, starts_repeat: isTicked })}
      />
      <RepeatTick
        label="Repeat ends after this bar"
        isTicked={signs.ends_repeat}
        onChange={(isTicked) => onChange({ ...signs, ends_repeat: isTicked })}
      />
      <label className={styles.editHint}>
        Ending (1, 2 …){' '}
        <input
          type="text"
          // A new ending from the server replaces what was typed.
          key={shownEnding}
          defaultValue={shownEnding}
          maxLength={MAXIMUM_ENDING_LENGTH}
          onBlur={(event) => changeEnding(event.currentTarget)}
        />
      </label>
    </form>
  )
}
