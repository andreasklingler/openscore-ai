import type { NotePlace } from '../../api/review.ts'
import styles from './NoteBox.module.css'
import { describeReading } from './noteEditing.ts'
import type { NoteCorrections } from './useNoteCorrections.ts'

type NoteEditLineProps = {
  place: NotePlace | undefined
  isPinned: boolean
  corrections: NoteCorrections
  isSheetWrong: boolean
}

/** What the note says now, and, once the box is pinned, the keys that change it. */
export function NoteEditLine({ place, isPinned, corrections, isSheetWrong }: NoteEditLineProps) {
  if (place === undefined) {
    return null
  }
  const { readingOf, isSaving } = corrections
  return (
    <>
      <p className={styles.reason}>
        <strong>{describeReading(readingOf(place))}</strong>
        {isSaving && ' · saving…'}
      </p>
      <p className={styles.editHint}>
        {isPinned
          ? 'Arrows: pitch. # b n. 1 2 4 8 6 3: length. Dot. R: rest. T: tie. Delete. I: insert. Enter: it is right.'
          : 'Click to change.'}
      </p>
      {isPinned && (
        <label className={styles.editHint}>
          <input
            type="checkbox"
            checked={isSheetWrong}
            // Taking the mark back is an undo, like every change of the user's own.
            disabled={isSheetWrong}
            onChange={() => corrections.markSheetWrong(place)}
          />{' '}
          The sheet is wrong here{isSheetWrong && ' (Ctrl+Z takes it back)'}
        </label>
      )}
    </>
  )
}
