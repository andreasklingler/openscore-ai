import { describe, expect, it } from 'vitest'

import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import {
  isAnyJobInProgress,
  isJobInProgress,
  shownJobState,
  summarizePageProgress,
} from './jobProgress.ts'

describe('isJobInProgress', () => {
  it('is true while the worker reads the pages', () => {
    expect(isJobInProgress(sampleJob({ state: 'transcribing' }))).toBe(true)
  })

  it('is true while a page is retried', () => {
    expect(isJobInProgress(sampleJob({ state: 'retrying_page' }))).toBe(true)
  })

  it('is false once the job is ready for review', () => {
    expect(isJobInProgress(sampleJob({ state: 'ready_for_review' }))).toBe(false)
  })

  it('is false for a failed job', () => {
    expect(isJobInProgress(sampleJob({ state: 'failed' }))).toBe(false)
  })
})

describe('isAnyJobInProgress', () => {
  it('is true when one of the jobs is in progress', () => {
    const jobs = [sampleJob({ state: 'reviewed' }), sampleJob({ state: 'preparing' })]

    expect(isAnyJobInProgress(jobs)).toBe(true)
  })

  it('is false when no job is in progress', () => {
    const jobs = [sampleJob({ state: 'reviewed' }), sampleJob({ state: 'failed' })]

    expect(isAnyJobInProgress(jobs)).toBe(false)
  })

  it('is false without jobs', () => {
    expect(isAnyJobInProgress([])).toBe(false)
  })
})

describe('summarizePageProgress', () => {
  it('counts read and failed pages as finished', () => {
    const job = sampleJob({
      page_count: 4,
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'failed', failure_reason: 'refused' }),
        samplePage({ page_number: 3, status: 'reading' }),
        samplePage({ page_number: 4, status: 'retry_queued' }),
      ],
    })

    expect(summarizePageProgress(job)).toEqual({ finishedPageCount: 2, pageCount: 4 })
  })

  it('is null while the page count is unknown', () => {
    const job = sampleJob({ state: 'preparing', page_count: null, pages: [] })

    expect(summarizePageProgress(job)).toBeNull()
  })
})

describe('a job waiting for its parts to be checked', () => {
  it('waits for the user until confirmed, then counts as waiting to start', () => {
    const waiting = sampleJob({ state: 'awaiting_choice' })
    const confirmed = sampleJob({ state: 'awaiting_choice', has_reading_choice: true })

    expect(isJobInProgress(waiting)).toBe(false)
    expect(shownJobState(waiting)).toBe('awaiting_choice')
    expect(isJobInProgress(confirmed)).toBe(true)
    expect(shownJobState(confirmed)).toBe('uploaded')
  })
})
