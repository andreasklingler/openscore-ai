import { setWords } from '../../api/noteSigns.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

export function useWords({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<string>({ placesVersion, noteSteps })

  function wordsOf(place: NotePlace): string {
    return sent.shownValue({ key: place.element_id, loaded: place.words })
  }

  function changeWords({
    place,
    expected,
    words,
  }: {
    place: NotePlace
    expected: NoteReading
    words: string
  }): void {
    const elementId = place.element_id
    const expectedWords = wordsOf(place)
    if (words === expectedWords) {
      return
    }
    const change = { jobId, elementId, expected, expectedWords, words }
    const save = (scoreVersion: number) => setWords({ ...change, scoreVersion })
    sent.send({ key: elementId, value: words, save })
  }

  return { wordsOf, changeWords, forgetAll: sent.forgetAll }
}
