import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { selectedIssueOf } from './issueSelection.ts'

const FIRST_ISSUE = sampleIssue({ issue_id: 'first' })
const SECOND_ISSUE = sampleIssue({ issue_id: 'second' })

describe('selectedIssueOf', () => {
  it('selects the first open issue when the user selected none', () => {
    const openIssues = [FIRST_ISSUE, SECOND_ISSUE]

    expect(selectedIssueOf({ openIssues, selectedIssueId: null })).toBe(FIRST_ISSUE)
  })

  it('keeps the issue the user selected while it is open', () => {
    const openIssues = [FIRST_ISSUE, SECOND_ISSUE]

    expect(selectedIssueOf({ openIssues, selectedIssueId: 'second' })).toBe(SECOND_ISSUE)
  })

  it('falls back to the first open issue once the selected one is gone', () => {
    const openIssues = [SECOND_ISSUE]

    expect(selectedIssueOf({ openIssues, selectedIssueId: 'first' })).toBe(SECOND_ISSUE)
  })

  it('selects nothing when no issue is open', () => {
    expect(selectedIssueOf({ openIssues: [], selectedIssueId: 'first' })).toBeNull()
  })
})
