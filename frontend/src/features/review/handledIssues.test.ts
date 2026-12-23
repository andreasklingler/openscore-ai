import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { casesFirst, splitByHandling } from './handledIssues.ts'

const handled = sampleIssue({ issue_id: 'handled', is_handled_automatically: true })
const openCase = sampleIssue({ issue_id: 'case' })

describe('handled issues', () => {
  it('keeps what the app handled apart from the cases', () => {
    expect(splitByHandling([handled, openCase])).toEqual({
      cases: [openCase],
      handled: [handled],
    })
  })

  it('puts the cases first', () => {
    expect(casesFirst([handled, openCase])).toEqual([openCase, handled])
  })
})
