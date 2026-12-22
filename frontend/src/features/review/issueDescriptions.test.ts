import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { describeIssueLocation, describeSuggestedAction } from './issueDescriptions.ts'

describe('describeIssueLocation', () => {
  it('names the page and the measure counted from 1', () => {
    const issue = sampleIssue({ page_number: 2, measure_index: 4 })

    expect(describeIssueLocation(issue)).toBe('Page 2, measure 5')
  })

  it('names only the page of a page issue', () => {
    const issue = sampleIssue({ level: 'page', page_number: 3, measure_index: null })

    expect(describeIssueLocation(issue)).toBe('Page 3')
  })

  it('names only the measure when the page is unknown', () => {
    const issue = sampleIssue({ page_number: null, measure_index: 0 })

    expect(describeIssueLocation(issue)).toBe('Measure 1')
  })

  it('names the whole score for a score issue', () => {
    const issue = sampleIssue({ level: 'score', page_number: null, measure_index: null })

    expect(describeIssueLocation(issue)).toBe('Whole score')
  })
})

describe('describeSuggestedAction', () => {
  it('describes the suggested fix in words', () => {
    const issue = sampleIssue({
      suggested_action: 'fix',
      fix_description: 'Change to F#4, quarter',
    })

    expect(describeSuggestedAction(issue)).toBe('Suggested fix: Change to F#4, quarter')
  })

  it('says a fix is available when it has no description', () => {
    const issue = sampleIssue({ suggested_action: 'fix', fix_description: null })

    expect(describeSuggestedAction(issue)).toBe('A suggested fix is available.')
  })

  it('suggests reading a page again', () => {
    const issue = sampleIssue({ suggested_action: 'retry_page', fix_description: null })

    expect(describeSuggestedAction(issue)).toBe('Suggested: read this page again.')
  })

  it('says when there is no suggestion', () => {
    const issue = sampleIssue({ suggested_action: null, fix_description: null })

    expect(describeSuggestedAction(issue)).toBe('No suggested fix.')
  })
})

describe('describeIssueLocation with a part', () => {
  it('names the part and voice before the page and measure', () => {
    const issue = sampleIssue({ part_label: 'S/A voice 2', page_number: 2, measure_index: 11 })

    expect(describeIssueLocation(issue)).toBe('S/A voice 2 · Page 2, measure 12')
  })
})
