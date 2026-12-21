import { describe, expect, it } from 'vitest'

import { progressPercent } from './progressPercent.ts'

describe('progressPercent', () => {
  it('is the share of done items in percent', () => {
    expect(progressPercent({ doneCount: 1, totalCount: 4 })).toBe(25)
  })

  it('is 0 when nothing is done yet', () => {
    expect(progressPercent({ doneCount: 0, totalCount: 3 })).toBe(0)
  })

  it('is 100 when everything is done', () => {
    expect(progressPercent({ doneCount: 3, totalCount: 3 })).toBe(100)
  })

  it('counts nothing to do as done', () => {
    expect(progressPercent({ doneCount: 0, totalCount: 0 })).toBe(100)
  })

  it('stays at 100 when more than everything is done', () => {
    expect(progressPercent({ doneCount: 5, totalCount: 3 })).toBe(100)
  })

  it('stays at 0 for a negative done count', () => {
    expect(progressPercent({ doneCount: -1, totalCount: 3 })).toBe(0)
  })
})
