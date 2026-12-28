import { useState } from 'react'

import { setSyllable } from '../../api/noteShapes.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'

/** A typed syllable, shown until places of the version that holds it are loaded. */
type SentSyllable = {
  syllable: string
  /** Null while it is not saved. */
  savedAsVersion: number | null
}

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
  const [sent, setSent] = useState<ReadonlyMap<string, SentSyllable>>(new Map())

  function syllableOf(place: NotePlace): string {
    const local = sent.get(place.element_id)
    if (local === undefined) {
      return place.syllable
    }
    const placesHoldIt = local.savedAsVersion !== null && placesVersion >= local.savedAsVersion
    return placesHoldIt ? place.syllable : local.syllable
  }

  function show({ elementId, local }: { elementId: string; local: SentSyllable }): void {
    setSent((syllables) => new Map(syllables).set(elementId, local))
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
    const written = normalizedSyllable(syllable)
    if (written === expectedSyllable) {
      return
    }
    show({ elementId, local: { syllable: written, savedAsVersion: null } })
    const change = { jobId, elementId, expected, expectedSyllable, syllable: written }
    async function send(scoreVersion: number): Promise<void> {
      await setSyllable({ ...change, scoreVersion })
      // A later entry may be waiting by now; it stays.
      setSent((syllables) => {
        const isLatest = syllables.get(elementId)?.syllable === written
        const saved = { syllable: written, savedAsVersion: scoreVersion + 1 }
        return isLatest ? new Map(syllables).set(elementId, saved) : syllables
      })
    }
    noteSteps.sendInOrder(send, { onRefused: forgetAll })
  }

  return { syllableOf, changeSyllable, forgetAll }
}
