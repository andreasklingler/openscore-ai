import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { type PointedNote, reasonsFor } from './pointedNote.ts'

/** A note of the second part: the drawn bar carries the first part's measure id. */
const SECOND_PART_NOTE: PointedNote = {
  elementId: 'P2-pg1-m1-v1-e1',
  measureId: 'P1-pg1-m1',
  noteRect: new DOMRect(),
  barRect: new DOMRect(),
}

describe('reasonsFor', () => {
  it('does not give a note the reason of another part’s bar', () => {
    const firstPartBarIssue = sampleIssue({
      level: 'measure',
      target_id: 'P1-pg1-m1',
      highlight_element_ids: ['P1-pg1-m1-v1-e1'],
    })

    expect(reasonsFor({ note: SECOND_PART_NOTE, openIssues: [firstPartBarIssue] })).toEqual([])
  })

  it('does not give a note the reason of another part’s empty bar', () => {
    const emptyBarIssue = sampleIssue({
      level: 'measure',
      target_id: 'P1-pg1-m1',
      highlight_element_ids: [],
      empty_bar_staff_indexes: [0],
    })

    expect(reasonsFor({ note: SECOND_PART_NOTE, openIssues: [emptyBarIssue] })).toEqual([])
  })
})
