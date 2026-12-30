import { type KeyboardEvent, useState } from 'react'
import { flushSync } from 'react-dom'

import { SyllableField } from './SyllableField.tsx'

const MAXIMUM_VERSE_NUMBER = 20

const STEPS_BY_KEY: Readonly<Record<string, number>> = { ArrowUp: -1, ArrowDown: 1 }

type VerseFieldsProps = {
  /** The verses the note already has words in, at least one. */
  verseCount: number
  syllableOf: (verseNumber: number) => string
  onChange: (input: { verseNumber: number; syllable: string }) => void
}

/** A field for each verse; as in MuseScore, Down and Up move between them and Down adds one. */
export function VerseFields({ verseCount, syllableOf, onChange }: VerseFieldsProps) {
  const [openedCount, setOpenedCount] = useState(1)
  const shownCount = Math.max(verseCount, openedCount)
  const verseNumbers = Array.from({ length: shownCount }, (_, index) => index + 1)

  function moveOrAddVerse(event: KeyboardEvent<HTMLDivElement>): void {
    const step = STEPS_BY_KEY[event.key]
    // With Shift or Ctrl the arrows select text as usual.
    if (step === undefined || event.shiftKey || event.ctrlKey) {
      return
    }
    event.preventDefault()
    const area = event.currentTarget
    const fields = Array.from(area.querySelectorAll('input'))
    const nextIndex = fields.findIndex((field) => field === event.target) + step
    if (nextIndex >= fields.length && nextIndex < MAXIMUM_VERSE_NUMBER) {
      // The new field has to be there before it can take the focus.
      flushSync(() => setOpenedCount(nextIndex + 1))
    }
    area.querySelectorAll('input')[nextIndex]?.focus({ preventScroll: true })
  }

  return (
    <div onKeyDown={moveOrAddVerse}>
      {verseNumbers.map((verseNumber) => (
        <SyllableField
          key={verseNumber}
          label={verseNumber === 1 ? 'Syllable (L)' : `Verse ${verseNumber}`}
          syllable={syllableOf(verseNumber)}
          onChange={(syllable) => onChange({ verseNumber, syllable })}
        />
      ))}
    </div>
  )
}
