import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import type { NoteCorrections } from './noteQueueTypes.ts'
import { useArticulations } from './useArticulations.ts'
import { useDynamics } from './useDynamics.ts'
import { useSpanners } from './useSpanners.ts'
import { useSyllables } from './useSyllables.ts'

type AnnotationsInput = {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
  /** What a change says the user saw on the note. */
  readingOf: (place: NotePlace) => NoteReading
  /** A new change clears the last message. */
  onChange: () => void
}

/** What stands under or over a note: its words, its marks and its dynamic. */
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

  const changeSpanner: NoteCorrections['changeSpanner'] = (change) => {
    onChange()
    spanners.changeSpanner({ ...change, expected: readingOf(change.place) })
  }

  return {
    spannerEndOf: spanners.spannerEndOf,
    changeSpanner,
    syllableOf: syllables.syllableOf,
    changeSyllable,
    articulationsOf: articulations.articulationsOf,
    toggleArticulation,
    dynamicOf: dynamics.dynamicOf,
    changeDynamic,
    forgetAll: () => {
      syllables.forgetAll()
      articulations.forgetAll()
      dynamics.forgetAll()
      spanners.forgetAll()
    },
  }
}
