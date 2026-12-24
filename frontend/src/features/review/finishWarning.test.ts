import { describe, expect, it } from 'vitest'

import { describeMissingPages } from './finishWarning.ts'

describe('describeMissingPages', () => {
  it('names one missing page', () => {
    expect(describeMissingPages([2])).toBe(
      'Page 2 could not be read and will be missing from the export.',
    )
  })
})
