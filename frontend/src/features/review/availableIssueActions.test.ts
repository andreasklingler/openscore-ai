import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { availableIssueActions } from './availableIssueActions.ts'

describe('availableIssueActions', () => {
  it('offers accept and keep for an element issue with a suggested fix', () => {
    const issue = sampleIssue({ level: 'element', suggested_action: 'fix' })

    expect(availableIssueActions(issue)).toEqual({
      canAccept: true,
      canKeep: true,
      pageNumberToRetry: null,
    })
  })

  it('offers only keep for a measure issue without a suggested fix', () => {
    const issue = sampleIssue({ level: 'measure', suggested_action: null, fix_description: null })

    expect(availableIssueActions(issue)).toEqual({
      canAccept: false,
      canKeep: true,
      pageNumberToRetry: null,
    })
  })

  it('offers only a retry of its page for a page issue', () => {
    const issue = sampleIssue({
      level: 'page',
      target_id: null,
      page_number: 3,
      suggested_action: 'retry_page',
    })

    expect(availableIssueActions(issue)).toEqual({
      canAccept: false,
      canKeep: false,
      pageNumberToRetry: 3,
    })
  })

  it('offers nothing for a page issue that suggests no retry', () => {
    const issue = sampleIssue({ level: 'page', page_number: 3, suggested_action: null })

    expect(availableIssueActions(issue)).toEqual({
      canAccept: false,
      canKeep: false,
      pageNumberToRetry: null,
    })
  })

  it('offers no Accept, also not by keyboard, for a corrected bar', () => {
    const issue = sampleIssue({ level: 'measure', is_pre_corrected: true })

    expect(availableIssueActions(issue).canAccept).toBe(false)
  })
})
