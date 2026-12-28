import { useState } from 'react'

import { setSyllable } from '../../api/noteShapes.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'

/** A sent syllable, shown until places of a later score version are loaded. */
type SentSyllable = { syllable: string; sentAtVersion: number }

export function useSyllables({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const [sent, setSent] = useState<ReadonlyMap<string, SentSyllable>>(new Map())

  function syllableOf(place: NotePlace): string {
    const local = sent.get(place.element_id)
    const isNewer = local !== undefined && placesVersion <= local.sentAtVersion
    return isNewer ? local.syllable : place.syllable
  }

  function forgetAll(): void {
    setSent(new Map())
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
    if (syllable === expectedSyllable) {
      return
    }
    const local = { syllable, sentAtVersion: placesVersion }
    setSent((syllables) => new Map(syllables).set(elementId, local))
    const change = { jobId, elementId, expected, expectedSyllable, syllable }
    noteSteps.sendInOrder((scoreVersion) => setSyllable({ ...change, scoreVersion }), {
      onRefused: forgetAll,
    })
  }

  return { syllableOf, changeSyllable, forgetAll }
}
