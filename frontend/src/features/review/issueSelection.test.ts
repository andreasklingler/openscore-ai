import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { issueIdAfterDecision, neighbourIssueId, selectedIssueOf } from './issueSelection.ts'

const FIRST_ISSUE = sampleIssue({ issue_id: 'first' })
const SECOND_ISSUE = sampleIssue({ issue_id: 'second' })
const THIRD_ISSUE = sampleIssue({ issue_id: 'third' })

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

describe('neighbourIssueId', () => {
  const openIssues = [FIRST_ISSUE, SECOND_ISSUE, THIRD_ISSUE]

  it('finds the next and the previous issue in review order', () => {
    expect(neighbourIssueId({ openIssues, currentIssueId: 'second', step: 'next' })).toBe('third')
    expect(neighbourIssueId({ openIssues, currentIssueId: 'second', step: 'previous' })).toBe(
      'first',
    )
  })

  it('finds nothing past either end of the list', () => {
    expect(neighbourIssueId({ openIssues, currentIssueId: 'third', step: 'next' })).toBeNull()
    expect(neighbourIssueId({ openIssues, currentIssueId: 'first', step: 'previous' })).toBeNull()
  })

  it('finds nothing for an issue that is not open', () => {
    expect(neighbourIssueId({ openIssues, currentIssueId: 'gone', step: 'next' })).toBeNull()
  })
})

describe('issueIdAfterDecision', () => {
  const openIssuesBefore = [FIRST_ISSUE, SECOND_ISSUE, THIRD_ISSUE]

  it('selects the issue that followed the decided one', () => {
    expect(
      issueIdAfterDecision({
        openIssuesBefore,
        decidedIssueId: 'first',
        openIssuesAfter: [SECOND_ISSUE, THIRD_ISSUE],
      }),
    ).toBe('second')
  })

  it('skips following issues the decision closed too', () => {
    expect(
      issueIdAfterDecision({
        openIssuesBefore,
        decidedIssueId: 'first',
        openIssuesAfter: [THIRD_ISSUE],
      }),
    ).toBe('third')
  })

  it('selects nothing after the last issue, so the first open issue is shown', () => {
    expect(
      issueIdAfterDecision({
        openIssuesBefore,
        decidedIssueId: 'third',
        openIssuesAfter: [FIRST_ISSUE, SECOND_ISSUE],
      }),
    ).toBeNull()
  })
})
