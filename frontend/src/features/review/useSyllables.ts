import { setSyllable } from '../../api/noteShapes.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

const HYPHEN = '-'

/** As the server writes it: at most one hyphen on each side, no spaces around the letters. */
function normalizedSyllable(typed: string): string {
  const written = typed.trim()
  const letters = written.replace(/^-+|-+$/g, '').trim()
  if (letters === '') {
    return written
  }
  const before = written.startsWith(HYPHEN) ? HYPHEN : ''
  const after = written.endsWith(HYPHEN) ? HYPHEN : ''
  return `${before}${letters}${after}`
}

export function useSyllables({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<string>({ placesVersion, noteSteps })

  function syllableOf(place: NotePlace): string {
    return sent.shownValue({ elementId: place.element_id, loaded: place.syllable })
  }

  function changeSyllable({
    place,
    expected,
    syllable,
  }: {
    place: NotePlace
    expected: NoteReading
    syllable: string
  }): void {
    const elementId = place.element_id
    const expectedSyllable = syllableOf(place)
    const written = normalizedSyllable(syllable)
    if (written === expectedSyllable) {
      return
    }
    const change = { jobId, elementId, expected, expectedSyllable, syllable: written }
    const save = (scoreVersion: number) => setSyllable({ ...change, scoreVersion })
    sent.send({ elementId, value: written, save })
  }

  return { syllableOf, changeSyllable, forgetAll: sent.forgetAll }
}
