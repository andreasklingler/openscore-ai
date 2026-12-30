import { setKeySignature } from '../../api/noteSigns.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

export function useKeySignature({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<number | null>({ placesVersion, noteSteps })

  function keyFifthsOf(place: NotePlace): number | null {
    return sent.shownValue({ key: place.element_id, loaded: place.key_fifths })
  }

  function changeKeySignature({
    place,
    expected,
    fifths,
  }: {
    place: NotePlace
    expected: NoteReading
    fifths: number
  }): void {
    const elementId = place.element_id
    const expectedFifths = keyFifthsOf(place)
    const change = { jobId, elementId, expected, expectedFifths, fifths }
    const save = (scoreVersion: number) => setKeySignature({ ...change, scoreVersion })
    sent.send({ key: elementId, value: fifths, save })
  }

  return { keyFifthsOf, changeKeySignature, forgetAll: sent.forgetAll }
}
