import type { NotePlace } from '../../api/review.ts'
import styles from './NoteBox.module.css'
import { describeReading } from './noteEditing.ts'
import type { NoteCorrections } from './useNoteCorrections.ts'

type NoteEditLineProps = {
  place: NotePlace | undefined
  isPinned: boolean
  corrections: NoteCorrections
}

/** What the note says now, and, once the box is pinned, the keys that change it. */
export function NoteEditLine({ place, isPinned, corrections }: NoteEditLineProps) {
  if (place === undefined) {
    return null
  }
  const { readingOf, isSaving, errorMessage } = corrections
  return (
    <>
      <p className={styles.reason}>
        <strong>{describeReading(readingOf(place))}</strong>
        {isSaving && ' · saving…'}
      </p>
      {errorMessage !== null && <p role="alert">Not saved: {errorMessage}</p>}
      <p className={styles.editHint}>
        {isPinned ? 'Arrows: pitch. # b n. 1 2 4 8 6 3: length. Dot.' : 'Click to change.'}
      </p>
    </>
  )
}
