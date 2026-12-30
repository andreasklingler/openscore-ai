import { describe, expect, it } from 'vitest'

import type { NotePlace } from '../../api/review.ts'
import { momentsFrom } from './followingNotes.ts'

function place(elementId: string, onset: number): NotePlace {
  return { element_id: elementId, staff_bar_id: 'P1-pg1-m1-s1', onset } as NotePlace
}

describe('momentsFrom', () => {
  it('counts a chord once and leaves out other voices and earlier notes', () => {
    const chord = [place('P1-pg1-m1-v1-e2-n1', 0.25), place('P1-pg1-m1-v1-e2-n2', 0.25)]
    const places = [
      place('P1-pg1-m1-v1-e1', 0),
      ...chord,
      place('P1-pg1-m1-v2-e1', 0.5),
      place('P1-pg1-m1-v1-e3', 0.5),
    ]

    const moments = momentsFrom({ place: places[2] as NotePlace, places })

    expect(moments.map((each) => each.element_id)).toEqual([
      'P1-pg1-m1-v1-e2-n1',
      'P1-pg1-m1-v1-e3',
    ])
  })
})
