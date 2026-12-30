import { setTimeSignature, type TimeSignature } from '../../api/noteSigns.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

export function useTimeSignature({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<TimeSignature | null>({ placesVersion, noteSteps })

  function timeSignatureOf(place: NotePlace): TimeSignature | null {
    return sent.shownValue({ key: place.element_id, loaded: place.time_signature })
  }

  function changeTimeSignature({
    place,
    expected,
    time,
  }: {
    place: NotePlace
    expected: NoteReading
    time: TimeSignature
  }): void {
    const elementId = place.element_id
    const expectedTime = timeSignatureOf(place)
    const change = { jobId, elementId, expected, expectedTime, time }
    const save = (scoreVersion: number) => setTimeSignature({ ...change, scoreVersion })
    sent.send({ key: elementId, value: time, save })
  }

  return { timeSignatureOf, changeTimeSignature, forgetAll: sent.forgetAll }
}
