import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { fetchHistory, type HistoryEntry } from '../../api/review.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { HistoryList } from './HistoryList.tsx'

vi.mock('../../api/review.ts')

const QUARTER = { note_value: 'quarter', dots: 0, tuplet: null } as const

function rest(syllable: string) {
  const reading = { kind: 'rest', duration: QUARTER, is_full_measure: false } as const
  return { reading, syllable }
}

const ENTRY: HistoryEntry = {
  version: 2,
  made_at: '2026-12-29T10:00:00Z',
  author: 'user',
  changes: [{ part_name: 'Alto', bar_name: '3', voice_number: 1, before: [], after: [rest('')] }],
}

describe('HistoryList', () => {
  it('shows who changed which bar once it is opened', async () => {
    vi.mocked(fetchHistory).mockResolvedValue([ENTRY])
    renderWithQueryClient(<HistoryList jobId="job" scoreVersion={2} />)

    await userEvent.click(screen.getByText('History'))

    expect(await screen.findByText('Alto, bar 3')).toBeInTheDocument()
    expect(screen.getByText('You')).toBeInTheDocument()
    expect(screen.getByText('After: Rest, quarter')).toBeInTheDocument()
  })
})
