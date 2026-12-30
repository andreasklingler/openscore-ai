import { describe, expect, it } from 'vitest'

import { doubtWarnings } from './doubtfulVoices.ts'
import { sampleIssue } from '../../testing/sampleReview.ts'

describe('doubtWarnings', () => {
  it('counts the places the user has to decide in each chosen voice', () => {
    const chosenVoices = [{ part_id: 'P2', name: 'Alto', shares_staff_with: null }]
    const openIssues = [
      sampleIssue({ part_name: 'Alto' }),
      sampleIssue({ part_name: 'Alto', is_handled_automatically: true }),
      sampleIssue({ part_name: 'Soprano' }),
    ]

    expect(doubtWarnings({ chosenVoices, openIssues })).toEqual([
      '1 doubtful place is left in Alto.',
    ])
  })
})
