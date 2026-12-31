import { describe, expect, it } from 'vitest'

import { doubtWarnings } from './doubtfulVoices.ts'
import { sampleIssue } from '../../testing/sampleReview.ts'

const VOICES = [
  { part_id: 'P1', name: 'Soprano', shares_staff_with: null, can_change_instrument: true },
  { part_id: 'P2', name: 'Alto', shares_staff_with: null, can_change_instrument: true },
]

describe('doubtWarnings', () => {
  it('counts the places the user has to decide in each chosen voice', () => {
    const chosenVoices = [
      { part_id: 'P2', name: 'Alto', shares_staff_with: null, can_change_instrument: true },
    ]
    const openIssues = [
      sampleIssue({ part_name: 'Alto' }),
      sampleIssue({ part_name: 'Alto', is_handled_automatically: true }),
      sampleIssue({ part_name: 'Soprano' }),
    ]

    expect(doubtWarnings({ voices: VOICES, chosenVoices, openIssues })).toEqual([
      '1 doubtful place is left in Alto.',
    ])
  })

  it('warns about a single voice, whose places the review gives no part name', () => {
    const voices = [
      { part_id: 'P1', name: 'Melody', shares_staff_with: null, can_change_instrument: true },
    ]
    const openIssues = [sampleIssue({ part_name: null })]

    expect(doubtWarnings({ voices, chosenVoices: voices, openIssues })).toEqual([
      '1 doubtful place is left in Melody.',
    ])
  })
})
