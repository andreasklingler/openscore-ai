import { describe, expect, it } from 'vitest'

import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import { describePagesBeingReadAgain, pageNumbersBeingReadAgain } from './pagesBeingReadAgain.ts'

describe('pageNumbersBeingReadAgain', () => {
  it('finds the queued and reading pages of a job that retries a page', () => {
    const job = sampleJob({
      state: 'retrying_page',
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'retry_queued' }),
        samplePage({ page_number: 3, status: 'reading' }),
        samplePage({ page_number: 4, status: 'failed', failure_reason: 'refused' }),
      ],
    })

    expect(pageNumbersBeingReadAgain(job)).toEqual([2, 3])
  })

  it('finds none while the job is not retrying a page', () => {
    const job = sampleJob({
      state: 'ready_for_review',
      pages: [samplePage({ page_number: 1, status: 'retry_queued' })],
    })

    expect(pageNumbersBeingReadAgain(job)).toEqual([])
  })
})

describe('describePagesBeingReadAgain', () => {
  it('names one page', () => {
    expect(describePagesBeingReadAgain([3])).toBe('Page 3 is being read again.')
  })

  it('names several pages', () => {
    expect(describePagesBeingReadAgain([2, 3])).toBe('Pages 2, 3 are being read again.')
  })
})
