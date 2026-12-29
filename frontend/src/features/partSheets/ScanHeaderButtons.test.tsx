import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { PartSheetResponse } from '../../api/apiClient.ts'
import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { ScanHeaderButtons } from './ScanHeaderButtons.tsx'

const READ_SCAN: PartSheetResponse = {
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

describe('ScanHeaderButtons', () => {
  it('counts the read scans that wait to be placed and opens them', async () => {
    const added = { ...READ_SCAN, source_number: 3, is_in_score: true }
    const checkingAPart = { ...READ_SCAN, source_number: 4, matched_part_id: 'P1' }
    const partSheets = [READ_SCAN, added, checkingAPart]
    stubFetchWithResponses([{ status: 200, body: { part_sheets: partSheets, score_parts: [] } }])
    const showScans = vi.fn()
    const user = userEvent.setup()
    renderWithQueryClient(<ScanHeaderButtons jobId="job" onShowScans={showScans} />)

    await user.click(await screen.findByRole('button', { name: '1 scan to place' }))

    expect(showScans).toHaveBeenCalledOnce()
  })
})
