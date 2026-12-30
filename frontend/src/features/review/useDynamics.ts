import { type Dynamic, setDynamic } from '../../api/noteShapes.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

export function useDynamics({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<Dynamic | null>({ placesVersion, noteSteps })

  function dynamicOf(place: NotePlace): Dynamic | null {
    return sent.shownValue({ key: place.element_id, loaded: place.dynamic })
  }

  function changeDynamic({
    place,
    expected,
    dynamic,
  }: {
    place: NotePlace
    expected: NoteReading
    dynamic: Dynamic | null
  }): void {
    const elementId = place.element_id
    const expectedDynamic = dynamicOf(place)
    const change = { jobId, elementId, expected, expectedDynamic, dynamic }
    const save = (scoreVersion: number) => setDynamic({ ...change, scoreVersion })
    sent.send({ key: elementId, value: dynamic, save })
  }

  return { dynamicOf, changeDynamic, forgetAll: sent.forgetAll }
}
