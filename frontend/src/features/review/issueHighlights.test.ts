import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { pageHighlightOfIssue, scoreHighlightIdOfIssue } from './issueHighlights.ts'

const BOX = { x0: 0.1, y0: 0.2, x1: 0.3, y1: 0.4 }

describe('pageHighlightOfIssue', () => {
  it('highlights the box of an element issue on its page', () => {
    const issue = sampleIssue({ level: 'element', page_number: 2, box: BOX })

    expect(pageHighlightOfIssue(issue)).toEqual({ kind: 'box', pageNumber: 2, box: BOX })
  })

  it('highlights the box of a measure issue on its page', () => {
    const issue = sampleIssue({ level: 'measure', page_number: 1, box: BOX })

    expect(pageHighlightOfIssue(issue)).toEqual({ kind: 'box', pageNumber: 1, box: BOX })
  })

  it('outlines the whole page for a page issue', () => {
    const issue = sampleIssue({ level: 'page', page_number: 3, target_id: null, box: null })

    expect(pageHighlightOfIssue(issue)).toEqual({ kind: 'whole_page', pageNumber: 3 })
  })

  it('highlights nothing for a score issue', () => {
    const issue = sampleIssue({ level: 'score', page_number: null, target_id: null, box: null })

    expect(pageHighlightOfIssue(issue)).toBeNull()
  })

  it('highlights nothing for a part issue', () => {
    const issue = sampleIssue({ level: 'part', page_number: 1, target_id: 'P1', box: BOX })

    expect(pageHighlightOfIssue(issue)).toBeNull()
  })

  it('highlights nothing for an element issue without a box', () => {
    const issue = sampleIssue({ level: 'element', page_number: 1, box: null })

    expect(pageHighlightOfIssue(issue)).toBeNull()
  })
})

describe('scoreHighlightIdOfIssue', () => {
  it('highlights the note of an element issue', () => {
    const issue = sampleIssue({ level: 'element', target_id: 'P1-pg1-m1-v1-e2' })

    expect(scoreHighlightIdOfIssue(issue)).toBe('P1-pg1-m1-v1-e2')
  })

  it('highlights the measure of a measure issue', () => {
    const issue = sampleIssue({ level: 'measure', target_id: 'P1-pg1-m1' })

    expect(scoreHighlightIdOfIssue(issue)).toBe('P1-pg1-m1')
  })

  it.each(['page', 'part', 'score'] as const)('highlights nothing for a %s issue', (level) => {
    const issue = sampleIssue({ level, target_id: 'P1' })

    expect(scoreHighlightIdOfIssue(issue)).toBeNull()
  })
})
