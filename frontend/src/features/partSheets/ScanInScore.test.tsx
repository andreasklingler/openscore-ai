import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { PartSheetResponse, PlacementSuggestionResponse } from '../../api/apiClient.ts'
import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { ScanInScore } from './ScanInScore.tsx'

const JOB_ID = '7d1f3c52-2b8e-4a39-9f43-6c1e0b5f2a10'

const SCAN: PartSheetResponse = {
  source_number: 2,
  upload_file_name: 'page.jpg',
  state: 'read',
  failure_reason: null,
  page_count: 1,
  matched_part_id: null,
  suggested_part_id: null,
  is_in_score: false,
  check_state: null,
}

const SUGGESTION: PlacementSuggestionResponse = {
  score_version: 3,
  score_bar_count: 10,
  can_be_added: true,
  is_part_sheet: false,
  pages: [{ page_number: 1, kind: 'better_version', first_bar_index: 4, bar_count: 8 }],
}

async function openPlacement(suggestion: PlacementSuggestionResponse) {
  const fakeFetch = stubFetchWithResponses([{ status: 200, body: suggestion }])
  const user = userEvent.setup()
  renderWithQueryClient(<ScanInScore jobId={JOB_ID} partSheet={SCAN} />)
  await user.click(screen.getByRole('button', { name: 'Add page.jpg to the score' }))
  return { user, fakeFetch }
}

describe('ScanInScore', () => {
  it('presets the suggestion and adds the page as the user confirms it', async () => {
    const { user, fakeFetch } = await openPlacement(SUGGESTION)
    expect(await screen.findByLabelText('Bar where page 1 starts')).toHaveValue(5)
    expect(screen.getByLabelText('Bars page 1 replaces')).toHaveValue(6)

    await user.click(screen.getByRole('button', { name: 'Add to score' }))

    const posted = fakeFetch.mock.calls
      .map(([request]) => request)
      .find((request) => request.method === 'POST')
    expect(await posted?.json()).toEqual({
      score_version: 3,
      pages: [{ page_number: 1, first_bar_index: 4, replaced_bar_count: 6 }],
    })
  })

  it('cannot add bars the score does not have room for', async () => {
    const { user } = await openPlacement(SUGGESTION)
    const count = await screen.findByLabelText('Bars page 1 replaces')

    await user.clear(count)
    await user.type(count, '9')

    expect(screen.getByRole('button', { name: 'Add to score' })).toBeDisabled()
  })

  it('says why a scan of one part cannot be added', async () => {
    await openPlacement({ ...SUGGESTION, can_be_added: false })

    expect(await screen.findByText(/does not have every part/)).toBeInTheDocument()
  })

  it('takes a scan out of the score on the version the score is at', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: SUGGESTION }])
    const user = userEvent.setup()
    renderWithQueryClient(<ScanInScore jobId={JOB_ID} partSheet={{ ...SCAN, is_in_score: true }} />)

    await user.click(screen.getByRole('button', { name: 'Take page.jpg out of the score' }))

    const sent = fakeFetch.mock.calls.map(([request]) => `${request.method} ${request.url}`)
    expect(sent).toContain(
      `DELETE ${window.location.origin}/api/v1/jobs/${JOB_ID}/part-sheets/2/placement?score_version=3`,
    )
  })
})
