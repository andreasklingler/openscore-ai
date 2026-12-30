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

/** One verse of the words under a note. */
type Verse = { place: NotePlace; verseNumber: number }

/** Each verse of a note is saved and shown on its own. */
function keyOf({ place, verseNumber }: Verse): string {
  return `${place.element_id}#${verseNumber}`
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

  function syllableOf({ place, verseNumber }: Verse): string {
    const written = [place.syllable, ...place.further_syllables]
    const key = keyOf({ place, verseNumber })
    return sent.shownValue({ elementId: key, loaded: written[verseNumber - 1] ?? '' })
  }

  function changeSyllable({
    place,
    verseNumber,
    expected,
    syllable,
  }: Verse & { expected: NoteReading; syllable: string }): void {
    const elementId = place.element_id
    const expectedSyllable = syllableOf({ place, verseNumber })
    const written = normalizedSyllable(syllable)
    if (written === expectedSyllable) {
      return
    }
    const note = { jobId, elementId, expected, verseNumber }
    const change = { ...note, expectedSyllable, syllable: written }
    const save = (scoreVersion: number) => setSyllable({ ...change, scoreVersion })
    sent.send({ elementId: keyOf({ place, verseNumber }), value: written, save })
  }

  return { syllableOf, changeSyllable, forgetAll: sent.forgetAll }
}
