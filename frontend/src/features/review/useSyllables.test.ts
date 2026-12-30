import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { NotePlace } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSyllables } from './useSyllables.ts'

const PLACE = {
  element_id: 'P1-pg1-m1-v1-e1',
  syllable: '',
  further_syllables: [] as string[],
} as NotePlace
const VERSE = { place: PLACE, verseNumber: 1 }
const REST = {
  kind: 'rest',
  duration: { note_value: 'quarter', dots: 0, tuplet: null },
  is_full_measure: false,
} as const

describe('useSyllables', () => {
  it('shows a typed syllable until it is saved, also when other saves move the places on', () => {
    // Nothing is sent: the syllable stays unsaved.
    const noteSteps = { sendInOrder: () => {} } as unknown as NoteSteps
    const { result, rerender } = renderHook(
      (placesVersion: number) => useSyllables({ jobId: 'job', placesVersion, noteSteps }),
      { initialProps: 1 },
    )

    act(() => result.current.changeSyllable({ ...VERSE, expected: REST, syllable: ' - ri - ' }))
    rerender(2)

    expect(result.current.syllableOf(VERSE)).toBe('-ri-')
  })
})
