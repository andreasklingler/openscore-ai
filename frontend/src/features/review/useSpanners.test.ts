import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { NotePlace } from '../../api/review.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSpanners } from './useSpanners.ts'

function place(elementId: string, onset: number): NotePlace {
  const note = { element_id: elementId, staff_bar_id: 'P1-pg1-m1-s1', onset, spanners: [] }
  return note as unknown as NotePlace
}

const PLACES = [
  place('P1-pg1-m1-v1-e1', 0),
  place('P1-pg1-m1-v1-e2', 0.25),
  place('P1-pg1-m1-v1-e3', 0.5),
]
const FIRST = PLACES[0] as NotePlace
const REST = {
  kind: 'rest',
  duration: { note_value: 'quarter', dots: 0, tuplet: null },
  is_full_measure: false,
} as const

describe('useSpanners', () => {
  it('puts a slur to the next note, makes it longer and shorter, and takes it off', () => {
    // Nothing is sent: the changes stay unsaved.
    const noteSteps = { sendInOrder: () => {} } as unknown as NoteSteps
    const { result } = renderHook(() => useSpanners({ jobId: 'job', placesVersion: 1, noteSteps }))
    const note = { place: FIRST, places: PLACES, expected: REST }
    const end = () => result.current.spannerEndOf({ place: FIRST, kind: 'slur' })
    const ends: (string | null)[] = []

    for (const action of ['slur', 'longer', 'shorter', 'shorter', 'slur'] as const) {
      act(() => result.current.changeSpanner({ ...note, action }))
      ends.push(end())
    }

    const [, second, third] = PLACES.map((each) => each.element_id)
    expect(ends).toEqual([second, third, second, second, null])
  })
})
