import { describe, expect, it } from 'vitest'

import { shouldRetryQuery } from '../../api/queryRetry.ts'
import { ScoreRenderingError } from './verovioScoreRenderer.ts'

describe('shouldRetryQuery', () => {
  it('never retries a score that cannot be drawn', () => {
    expect(shouldRetryQuery(0, new ScoreRenderingError())).toBe(false)
  })
})
