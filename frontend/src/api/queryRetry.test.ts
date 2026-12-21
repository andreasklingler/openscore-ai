import { describe, expect, it } from 'vitest'

import { ApiRequestError } from './apiRequestError.ts'
import { ScoreRenderingError } from '../features/review/verovioScoreRenderer.ts'
import { MAXIMUM_QUERY_RETRY_COUNT, shouldRetryQuery } from './queryRetry.ts'

const NETWORK_FAILURE = new TypeError('Failed to fetch')

describe('shouldRetryQuery', () => {
  it('never retries an answer of the backend', () => {
    const backendAnswer = new ApiRequestError({ code: 'not_found', message: 'No such job.' })

    expect(shouldRetryQuery(0, backendAnswer)).toBe(false)
  })

  it('never retries a score that cannot be drawn', () => {
    expect(shouldRetryQuery(0, new ScoreRenderingError())).toBe(false)
  })

  it('retries a network failure up to the limit', () => {
    expect(shouldRetryQuery(MAXIMUM_QUERY_RETRY_COUNT - 1, NETWORK_FAILURE)).toBe(true)
    expect(shouldRetryQuery(MAXIMUM_QUERY_RETRY_COUNT, NETWORK_FAILURE)).toBe(false)
  })
})
