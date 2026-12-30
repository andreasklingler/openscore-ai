import type { NotePlace } from '../../api/review.ts'
import { ArticulationButtons } from './ArticulationButtons.tsx'
import { BarButtons } from './BarButtons.tsx'
import { DynamicSelect } from './DynamicSelect.tsx'
import { KeySignatureSelect } from './KeySignatureSelect.tsx'
import { RepeatFields } from './RepeatFields.tsx'
import { SpannerButtons } from './SpannerButtons.tsx'
import { SPANNER_KINDS } from './useSpanners.ts'
import styles from './NoteBox.module.css'
import { describeReading } from '../../lib/readingText.ts'
import { TimeSignatureField } from './TimeSignatureField.tsx'
import { VerseFields } from './VerseFields.tsx'
import { WordsField } from './WordsField.tsx'
import type { NoteCorrections } from './noteQueueTypes.ts'

type NoteEditLineProps = {
  place: NotePlace | undefined
  isPinned: boolean
  corrections: NoteCorrections
  isSheetMistake: boolean
  /** All notes of the score, to find the ones that follow. */
  places: readonly NotePlace[]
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
export function NoteEditLine({
  place,
  places,
  isPinned,
  corrections,
  isSheetMistake,
}: NoteEditLineProps) {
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
          ? 'Keys as in MuseScore. A to G, Up, Down (Ctrl: octave): pitch. Shift+A to G: add to chord. - = +: flat, natural, sharp. 1 to 7: length, 5 is a quarter. Dot. 0 or Delete: rest. T: tie. Left, Right: next note. Ctrl+L: syllable (Down: next verse). Alt+Shift+T: tempo or other words. Shift+S N V O: staccato, tenuto, accent, marcato. S, <, >: slur, hairpins; Shift+Left, Right: their end. I: insert. Shift+Delete: remove. Insert: bar before. Ctrl+Delete: remove bar. Enter: it is right.'
          : 'Click to change.'}
      </p>
      {isPinned && readingOf(place).kind === 'note' && (
        <VerseFields
          // Another note gets its own fields.
          key={`verses-${place.element_id}`}
          verseCount={1 + place.further_syllables.length}
          syllableOf={(verseNumber) => corrections.syllableOf({ place, verseNumber })}
          onChange={({ verseNumber, syllable }) =>
            corrections.changeSyllable({ place, verseNumber, syllable })
          }
        />
      )}
      {isPinned && (
        <ArticulationButtons
          chosen={corrections.articulationsOf(place)}
          readingKind={readingOf(place).kind}
          onToggle={(articulation) => corrections.toggleArticulation({ place, articulation })}
        />
      )}
      {isPinned && (
        <DynamicSelect
          chosen={corrections.dynamicOf(place)}
          onChange={(dynamic) => corrections.changeDynamic({ place, dynamic })}
        />
      )}
      {isPinned && (
        <WordsField
          // Another note gets its own field.
          key={`words-${place.element_id}`}
          words={corrections.wordsOf(place)}
          onChange={(words) => corrections.changeWords({ place, words })}
        />
      )}
      {isPinned && (
        <RepeatFields
          // Another note gets its own fields.
          key={`repeats-${place.element_id}`}
          signs={corrections.repeatSignsOf(place)}
          onChange={(signs) => corrections.changeRepeatSigns({ place, signs })}
        />
      )}
      {isPinned && (
        <TimeSignatureField
          // Another note gets its own field.
          key={`time-${place.element_id}`}
          timeSignature={corrections.timeSignatureOf(place)}
          onChange={(timeSignature) => corrections.changeTimeSignature({ place, timeSignature })}
        />
      )}
      {isPinned && (
        <KeySignatureSelect
          fifths={corrections.keyFifthsOf(place)}
          onChange={(fifths) => corrections.changeKeySignature({ place, fifths })}
        />
      )}
      {isPinned && <BarButtons onChange={(action) => corrections.changeBar({ place, action })} />}
      {isPinned && (
        <SpannerButtons
          chosen={SPANNER_KINDS.filter(
            (kind) => corrections.spannerEndOf({ place, kind }) !== null,
          )}
          onAction={(action) => corrections.changeSpanner({ place, places, action })}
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
