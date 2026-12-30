import type { NotePlace } from '../../api/review.ts'
import { ArticulationButtons } from './ArticulationButtons.tsx'
import styles from './NoteBox.module.css'
import { describeReading } from '../../lib/readingText.ts'
import { SyllableField } from './SyllableField.tsx'
import type { NoteCorrections } from './noteQueueTypes.ts'

type NoteEditLineProps = {
  place: NotePlace | undefined
  isPinned: boolean
  corrections: NoteCorrections
  isSheetMistake: boolean
}

/** Ticked once, it stays: taking the mark back is an undo, like every change of the user's own. */
function SheetMistakeTick({ isTicked, onTick }: { isTicked: boolean; onTick: () => void }) {
  return (
    <label className={styles.editHint}>
      <input
        type="checkbox"
        checked={isTicked}
        disabled={isTicked}
        onChange={(event) => {
          // A focused input would keep the note keys, Ctrl+Z among them, to itself.
          event.currentTarget.blur()
          onTick()
        }}
      />{' '}
      The sheet is wrong here{isTicked && ' (Ctrl+Z takes it back)'}
    </label>
  )
}

/** What the note says now, and, once the box is pinned, the keys that change it. */
export function NoteEditLine({ place, isPinned, corrections, isSheetMistake }: NoteEditLineProps) {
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
          ? 'Arrows: pitch. # b n. 1 2 4 8 6 3: length. Dot. R: rest. T: tie. Delete. I: insert. L: syllable. Shift+S N V O: staccato, tenuto, accent, marcato. Enter: it is right.'
          : 'Click to change.'}
      </p>
      {isPinned && readingOf(place).kind === 'note' && (
        <SyllableField
          // Another note gets its own field.
          key={place.element_id}
          syllable={corrections.syllableOf(place)}
          onChange={(syllable) => corrections.changeSyllable({ place, syllable })}
        />
      )}
      {isPinned && (
        <ArticulationButtons
          chosen={corrections.articulationsOf(place)}
          isRest={readingOf(place).kind === 'rest'}
          onToggle={(articulation) => corrections.toggleArticulation({ place, articulation })}
        />
      )}
      {isPinned && (
        <SheetMistakeTick
          isTicked={isSheetMistake || corrections.isBeingMarked(place.element_id)}
          onTick={() => corrections.markAsSheetMistake(place)}
        />
      )}
    </>
  )
}
