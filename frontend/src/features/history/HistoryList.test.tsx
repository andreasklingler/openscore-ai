import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { putBarBack } from '../../api/noteShapes.ts'
import { fetchHistory, type HistoryEntry } from '../../api/review.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { HistoryList } from './HistoryList.tsx'

vi.mock('../../api/review.ts')
vi.mock('../../api/noteShapes.ts')

const QUARTER = { note_value: 'quarter', dots: 0, tuplet: null } as const

function rest(syllable: string) {
  const reading = { kind: 'rest', duration: QUARTER, is_full_measure: false } as const
  return { reading, syllable }
}

const ENTRY: HistoryEntry = {
  version: 2,
  made_at: '2026-12-29T10:00:00Z',
  author: 'user',
  changes: [
    {
      voice_id: 'P1-pg1-m3-v1',
      part_name: 'Alto',
      bar_name: '3',
      voice_number: 1,
      before: [rest('la')],
      after: [rest('')],
    },
  ],
}

const prepareChange = () => Promise.resolve(5)

describe('HistoryList', () => {
  it('shows who changed which bar once it is opened', async () => {
    vi.mocked(fetchHistory).mockResolvedValue([ENTRY])
    renderWithQueryClient(
      <HistoryList jobId="job" scoreVersion={2} canChange prepareChange={prepareChange} />,
    )

    await userEvent.click(screen.getByText('History'))

    expect(await screen.findByText('Alto, bar 3')).toBeInTheDocument()
    expect(screen.getByText('You')).toBeInTheDocument()
    expect(screen.getByText('After: Rest, quarter')).toBeInTheDocument()
  })

  it('puts a bar back as it was before a change', async () => {
    vi.mocked(fetchHistory).mockResolvedValue([ENTRY])
    renderWithQueryClient(
      <HistoryList jobId="job" scoreVersion={4} canChange prepareChange={prepareChange} />,
    )
    await userEvent.click(screen.getByText('History'))

    await userEvent.click(await screen.findByRole('button', { name: 'Put back Alto, bar 3' }))

    expect(putBarBack).toHaveBeenCalledWith({
      jobId: 'job',
      voiceId: 'P1-pg1-m3-v1',
      changedInVersion: 2,
      scoreVersion: 5,
    })
  })

  it('says why a bar was not put back', async () => {
    vi.mocked(fetchHistory).mockResolvedValue([ENTRY])
    vi.mocked(putBarBack).mockRejectedValue(new Error('The bar reads like this already.'))
    renderWithQueryClient(
      <HistoryList jobId="job" scoreVersion={4} canChange prepareChange={prepareChange} />,
    )
    await userEvent.click(screen.getByText('History'))

    await userEvent.click(await screen.findByRole('button', { name: 'Put back Alto, bar 3' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('The bar reads like this already.')
  })

  it('puts back what the app changed only on the version it was listed on', async () => {
    const automatic = { ...ENTRY, author: 'automatic' as const, made_at: null }
    vi.mocked(fetchHistory).mockResolvedValue([automatic])
    renderWithQueryClient(
      <HistoryList jobId="job" scoreVersion={1} canChange prepareChange={prepareChange} />,
    )
    await userEvent.click(screen.getByText('History'))

    await userEvent.click(await screen.findByRole('button', { name: 'Put back Alto, bar 3' }))

    expect(putBarBack).toHaveBeenLastCalledWith(expect.objectContaining({ scoreVersion: 1 }))
  })
})
