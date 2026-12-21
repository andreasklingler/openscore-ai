import { describe, expect, it } from 'vitest'

import { sampleIssue, sampleReviewState } from '../../testing/sampleReview.ts'
import { decidedIssueCounts, describeDecidedIssues } from './decidedIssues.ts'

describe('decidedIssueCounts', () => {
  it('counts decided and open issues together as the total', () => {
    const reviewState = sampleReviewState({
      decided_count: 3,
      open_issues: [sampleIssue({ issue_id: 'first' }), sampleIssue({ issue_id: 'second' })],
    })

    expect(decidedIssueCounts(reviewState)).toEqual({ decidedCount: 3, totalCount: 5 })
  })

  it('has nothing left when no issue is open', () => {
    const reviewState = sampleReviewState({ decided_count: 0, open_issues: [] })

    expect(decidedIssueCounts(reviewState)).toEqual({ decidedCount: 0, totalCount: 0 })
  })
})

describe('describeDecidedIssues', () => {
  it('names the decided issues out of all issues', () => {
    expect(describeDecidedIssues({ decidedCount: 3, totalCount: 7 })).toBe('3 of 7 issues decided')
  })

  it('uses the singular for a single issue', () => {
    expect(describeDecidedIssues({ decidedCount: 0, totalCount: 1 })).toBe('0 of 1 issue decided')
  })
})
