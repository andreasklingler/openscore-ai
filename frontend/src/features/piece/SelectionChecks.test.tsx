import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { PartSheetResponse } from '../../api/apiClient.ts'
import { fetchPartSheets } from '../../api/partSheets.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleReviewState } from '../../testing/sampleReview.ts'
import { estimateCheck, fetchChecks } from '../checks/checksApi.ts'
import { SelectionChecks } from './SelectionChecks.tsx'

vi.mock('../../api/partSheets.ts')
vi.mock('../checks/checksApi.ts')

function readSheet(overrides: Partial<PartSheetResponse>): PartSheetResponse {
  return {
    source_number: 2,
    upload_file_name: 'soprano.pdf',
    state: 'read',
    failure_reason: null,
    page_count: 1,
    matched_part_id: 'P1',
    suggested_part_id: null,
    is_in_score: false,
    check_state: null,
    ...overrides,
  }
}

describe('SelectionChecks', () => {
  it('offers to compare only with read sheets of a selected part', async () => {
    vi.mocked(fetchPartSheets).mockResolvedValue({
      score_parts: [],
      part_sheets: [
        readSheet({ source_number: 2, upload_file_name: 'soprano.pdf' }),
        readSheet({ source_number: 3, upload_file_name: 'bass.pdf', matched_part_id: 'P4' }),
        readSheet({ source_number: 4, upload_file_name: 'alto.pdf', matched_part_id: null }),
        readSheet({ source_number: 5, upload_file_name: 'tenor.pdf', state: 'reading' }),
      ],
    })
    vi.mocked(fetchChecks).mockResolvedValue({ progress: null, proposals: [], dropped_count: 0 })
    vi.mocked(estimateCheck).mockResolvedValue({ bar_count: 1, cost_usd: 0, is_ai_enabled: true })

    renderWithQueryClient(
      <SelectionChecks
        jobId="job"
        reviewState={sampleReviewState()}
        bars={{ anchorBar: 0, firstBar: 0, lastBar: 0 }}
        partIds={['P1']}
      />,
    )

    expect(await screen.findByRole('button', { name: /with soprano.pdf/ })).toBeVisible()
    expect(screen.queryByRole('button', { name: /with (bass|alto|tenor).pdf/ })).toBeNull()
  })
})
