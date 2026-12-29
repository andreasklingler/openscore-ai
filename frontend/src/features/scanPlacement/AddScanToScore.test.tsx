import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { PlacementSuggestionResponse } from '../../api/apiClient.ts'
import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { AddScanToScore } from './AddScanToScore.tsx'
import { TakeScanOut } from './TakeScanOut.tsx'

const SCAN = { jobId: '7d1f3c52-2b8e-4a39-9f43-6c1e0b5f2a10', sourceNumber: 2 }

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
  renderWithQueryClient(<AddScanToScore scan={SCAN} fileName="page.jpg" />)
  await user.click(screen.getByRole('button', { name: 'Add page.jpg to the score' }))
  return { user, fakeFetch }
}

describe('AddScanToScore', () => {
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

  it('cannot replace bars past the end of the score', async () => {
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
})

describe('TakeScanOut', () => {
  it('takes a scan out of the score on the version the score is at', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: SUGGESTION }])
    const user = userEvent.setup()
    renderWithQueryClient(<TakeScanOut scan={SCAN} fileName="page.jpg" />)

    await user.click(screen.getByRole('button', { name: 'Take page.jpg out of the score' }))

    const url = `${window.location.origin}/api/v1/jobs/${SCAN.jobId}/part-sheets/2/placement?score_version=3`
    await waitFor(() => {
      const sent = fakeFetch.mock.calls.map(([request]) => `${request.method} ${request.url}`)
      expect(sent).toContain(`DELETE ${url}`)
    })
  })
})
