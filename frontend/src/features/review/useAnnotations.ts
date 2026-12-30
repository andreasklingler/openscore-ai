import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import type { NoteCorrections } from './noteQueueTypes.ts'
import { useArticulations } from './useArticulations.ts'
import { useDynamics } from './useDynamics.ts'
import { useKeySignature } from './useKeySignature.ts'
import { useRepeatSigns } from './useRepeatSigns.ts'
import { useSpanners } from './useSpanners.ts'
import { useSyllables } from './useSyllables.ts'
import { useTimeSignature } from './useTimeSignature.ts'
import { useWords } from './useWords.ts'

type AnnotationsInput = {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
  /** What a change says the user saw on the note. */
  readingOf: (place: NotePlace) => NoteReading
  /** A new change clears the last message. */
  onChange: () => void
}

/** What stands under or over a note: its syllables, its marks, its dynamic and the words there. */
export function useAnnotations({
  jobId,
  placesVersion,
  noteSteps,
  readingOf,
  onChange,
}: AnnotationsInput) {
  const input = { jobId, placesVersion, noteSteps }
  const syllables = useSyllables(input)
  const articulations = useArticulations(input)
  const dynamics = useDynamics(input)
  const spanners = useSpanners(input)
  const words = useWords(input)
  const repeats = useRepeatSigns(input)
  const times = useTimeSignature(input)
  const keys = useKeySignature(input)

  const changeSyllable: NoteCorrections['changeSyllable'] = (change) => {
    onChange()
    syllables.changeSyllable({ ...change, expected: readingOf(change.place) })
  }
  const toggleArticulation: NoteCorrections['toggleArticulation'] = (change) => {
    onChange()
    articulations.toggleArticulation({ ...change, expected: readingOf(change.place) })
  }
  const changeDynamic: NoteCorrections['changeDynamic'] = (change) => {
    onChange()
    dynamics.changeDynamic({ ...change, expected: readingOf(change.place) })
  }

  const changeWords: NoteCorrections['changeWords'] = (change) => {
    onChange()
    words.changeWords({ ...change, expected: readingOf(change.place) })
  }

  const changeRepeatSigns: NoteCorrections['changeRepeatSigns'] = (change) => {
    onChange()
    repeats.changeRepeatSigns({ ...change, expected: readingOf(change.place) })
  }

  const changeTimeSignature: NoteCorrections['changeTimeSignature'] = (change) => {
    onChange()
    times.changeTimeSignature({ ...change, expected: readingOf(change.place) })
  }

  const changeKeySignature: NoteCorrections['changeKeySignature'] = (change) => {
    onChange()
    keys.changeKeySignature({ ...change, expected: readingOf(change.place) })
  }

  const changeSpanner: NoteCorrections['changeSpanner'] = (change) => {
    onChange()
    spanners.changeSpanner({ ...change, expected: readingOf(change.place) })
  }

  /** What the note box reads and changes. */
  const forNoteBox = {
    spannerEndOf: spanners.spannerEndOf,
    changeSpanner,
    syllableOf: syllables.syllableOf,
    changeSyllable,
    articulationsOf: articulations.articulationsOf,
    toggleArticulation,
    dynamicOf: dynamics.dynamicOf,
    changeDynamic,
    wordsOf: words.wordsOf,
    changeWords,
    repeatSignsOf: repeats.repeatSignsOf,
    changeRepeatSigns,
    timeSignatureOf: times.timeSignatureOf,
    changeTimeSignature,
    keyFifthsOf: keys.keyFifthsOf,
    changeKeySignature,
  }

  return {
    forNoteBox,
    forgetAll: () => {
      syllables.forgetAll()
      articulations.forgetAll()
      dynamics.forgetAll()
      spanners.forgetAll()
      words.forgetAll()
      repeats.forgetAll()
      times.forgetAll()
      keys.forgetAll()
    },
  }
}
