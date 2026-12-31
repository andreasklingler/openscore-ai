import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { PracticeTracksForm } from './PracticeTracksForm.tsx'

/** Stands in for the worker, which the test environment cannot run: it records and answers. */
function stubTrackWorker() {
  const requests: unknown[] = []
  class FakeWorker extends EventTarget {
    postMessage(request: unknown): void {
      requests.push(request)
      const data = { kind: 'done', archive: new Blob() }
      this.dispatchEvent(new MessageEvent('message', { data }))
    }
    terminate(): void {}
  }
  vi.stubGlobal('Worker', FakeWorker)
  return requests
}

const PLAYBACK = {
  quarter_notes_per_minute: 60,
  measures: [{ measure_index: 0, start: 0, length: 4 }],
  measure_element_ids: [[]],
  lines: [
    { part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [] },
    { part_id: 'P2', part_name: 'Alto', voice_number: 1, notes: [] },
  ],
}

describe('PracticeTracksForm', () => {
  it('makes a track for every ticked voice with the chosen sound', async () => {
    stubFetchByPath({ '/api/v1/jobs/job-1/playback': { status: 200, body: PLAYBACK } })
    const requests = stubTrackWorker()
    renderWithQueryClient(<PracticeTracksForm jobId="job-1" semitones={0} />)

    await userEvent.click(await screen.findByRole('checkbox', { name: 'Soprano' }))
    await userEvent.click(screen.getByRole('radio', { name: 'That voice alone' }))
    await userEvent.click(screen.getByRole('button', { name: 'Make practice tracks' }))

    await waitFor(() => expect(requests).toHaveLength(1))
    expect(requests[0]).toMatchObject({
      voices: [{ key: 'P2-1', name: 'Alto' }],
      choice: { mix: 'alone', speedPercent: 100, hasCountIn: true },
    })
  })
})
