import { type Articulation, setArticulations } from '../../api/noteShapes.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import { articulationsFor } from '../../lib/articulationText.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

/** MuseScore's default keys; the capital letter is what Shift gives. */
const ARTICULATIONS_BY_KEY: Readonly<Record<string, Articulation>> = {
  S: 'staccato',
  N: 'tenuto',
  V: 'accent',
  O: 'marcato',
}

export function articulationOfKey(key: string): Articulation | undefined {
  return ARTICULATIONS_BY_KEY[key]
}

export function useArticulations({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<Articulation[]>({ placesVersion, noteSteps })

  function articulationsOf(place: NotePlace): Articulation[] {
    return sent.shownValue({ elementId: place.element_id, loaded: place.articulations })
  }

  /** Put the mark on the note, or take it off. A rest takes only a fermata. */
  function toggleArticulation({
    place,
    expected,
    articulation,
  }: {
    place: NotePlace
    expected: NoteReading
    articulation: Articulation
  }): void {
    const allowed = articulationsFor(expected.kind)
    if (!allowed.includes(articulation)) {
      return
    }
    const elementId = place.element_id
    // A note just made a rest has lost all but its fermata on the server too.
    const expectedArticulations = articulationsOf(place).filter((each) => allowed.includes(each))
    const isOnTheNote = expectedArticulations.includes(articulation)
    const articulations = isOnTheNote
      ? expectedArticulations.filter((each) => each !== articulation)
      : [...expectedArticulations, articulation]
    const change = { jobId, elementId, expected, expectedArticulations, articulations }
    const save = (scoreVersion: number) => setArticulations({ ...change, scoreVersion })
    sent.send({ elementId, value: articulations, save })
  }

  return { articulationsOf, toggleArticulation, forgetAll: sent.forgetAll }
}
