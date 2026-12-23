import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { issuesOfPart, partNamesOfIssues } from './partFilter.ts'

const SOPRANO = sampleIssue({ issue_id: 'soprano', part_name: 'Soprano' })
const ALTO = sampleIssue({ issue_id: 'alto', part_name: 'Alto' })
const PAGE = sampleIssue({ issue_id: 'page', part_name: null })

describe('partNamesOfIssues', () => {
  it('names each part once in issue order', () => {
    expect(partNamesOfIssues([SOPRANO, PAGE, ALTO, SOPRANO])).toEqual(['Soprano', 'Alto'])
  })
})

describe('issuesOfPart', () => {
  it('shows the part and the issues about no part', () => {
    const shown = issuesOfPart({ openIssues: [SOPRANO, ALTO, PAGE], partName: 'Alto' })

    expect(shown).toEqual([ALTO, PAGE])
  })

  it('shows everything without a chosen part', () => {
    const openIssues = [SOPRANO, ALTO]

    expect(issuesOfPart({ openIssues, partName: null })).toEqual(openIssues)
  })

  it('shows everything again once the part has no open issue', () => {
    const openIssues = [SOPRANO, PAGE]

    expect(issuesOfPart({ openIssues, partName: 'Alto' })).toEqual(openIssues)
  })
})
