import { type RepeatSigns, setRepeatSigns } from '../../api/noteSigns.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

export function useRepeatSigns({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<RepeatSigns>({ placesVersion, noteSteps })

  function repeatSignsOf(place: NotePlace): RepeatSigns {
    return sent.shownValue({ key: place.element_id, loaded: place.repeat_marks })
  }

  function changeRepeatSigns({
    place,
    expected,
    signs,
  }: {
    place: NotePlace
    expected: NoteReading
    signs: RepeatSigns
  }): void {
    const elementId = place.element_id
    const expectedSigns = repeatSignsOf(place)
    const change = { jobId, elementId, expected, expectedSigns, signs }
    const save = (scoreVersion: number) => setRepeatSigns({ ...change, scoreVersion })
    sent.send({ key: elementId, value: signs, save })
  }

  return { repeatSignsOf, changeRepeatSigns, forgetAll: sent.forgetAll }
}
