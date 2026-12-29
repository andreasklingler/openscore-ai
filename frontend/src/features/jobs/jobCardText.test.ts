import { describe, expect, it } from 'vitest'

import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import {
  describePageProgress,
  describePieceState,
  describeUploadDetails,
  formatUploadTime,
} from './jobCardText.ts'

const CREATED_AT = '2026-12-20T12:00:00Z'

describe('formatUploadTime', () => {
  it('shows date and time without seconds', () => {
    const expectedText = new Date(CREATED_AT).toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    })

    expect(formatUploadTime(CREATED_AT)).toBe(expectedText)
  })
})

describe('describeUploadDetails', () => {
  it('names the page count and the upload time', () => {
    const job = sampleJob({ page_count: 2, created_at: CREATED_AT })

    expect(describeUploadDetails(job)).toBe(`2 pages · uploaded ${formatUploadTime(CREATED_AT)}`)
  })
})

describe('describePageProgress', () => {
  it('counts the pages the worker is done with', () => {
    const job = sampleJob({
      page_count: 3,
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'failed', failure_reason: 'refused' }),
        samplePage({ page_number: 3, status: 'reading' }),
      ],
    })

    expect(describePageProgress(job)).toBe('2 of 3 pages done')
  })
})

describe('describePieceState', () => {
  it('names the scans and the coloured notes left', () => {
    const text = describePieceState(sampleJob({ scan_count: 2, coloured_note_count: 3 }))

    expect(text).toMatch(/^2 scans · 3 coloured notes left · changed /)
  })

  it('leaves the notes out before the score was checked', () => {
    const text = describePieceState(sampleJob({ coloured_note_count: null }))

    expect(text).toMatch(/^1 scan · changed /)
  })
})
