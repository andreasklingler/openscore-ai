import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { acceptProposals, type Checks, fetchChecks, rejectProposals } from '../../api/checks.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { CheckProgressLine } from './CheckProgressLine.tsx'
import { DroppedProposalsNote } from './DroppedProposalsNote.tsx'
import { ProposalList } from './ProposalList.tsx'

vi.mock('../../api/checks.ts')

const QUARTER = { note_value: 'quarter', dots: 0, tuplet: null } as const

function rest(syllable: string) {
  const reading = { kind: 'rest', duration: QUARTER, is_full_measure: false } as const
  return { reading, syllable }
}

function proposal(proposalId: number, barName: string): Checks['proposals'][number] {
  return {
    proposal_id: proposalId,
    certainty: 'likely',
    change: {
      voice_id: `P1-pg1-m${proposalId}-v1`,
      part_name: 'Alto',
      bar_name: barName,
      voice_number: 1,
      before: [rest('la')],
      after: [rest('')],
    },
  }
}

const CHECKS: Checks = {
  progress: { state: 'running', bar_count: 3, judged_count: 1, unjudged_count: 0 },
  proposals: [proposal(1, '3'), proposal(2, '4')],
  dropped_count: 1,
}

const list = (
  <ProposalList jobId="job" scoreVersion={1} canChange prepareChange={() => Promise.resolve(1)} />
)

describe('ProposalList', () => {
  it('accepts one proposal or all of them, and rejects one', async () => {
    vi.mocked(fetchChecks).mockResolvedValue(CHECKS)
    const user = userEvent.setup()
    renderWithQueryClient(list)

    await user.click(await screen.findByRole('button', { name: 'Accept Alto, bar 3' }))
    await user.click(screen.getByRole('button', { name: 'Reject Alto, bar 4' }))
    await user.click(screen.getByRole('button', { name: 'Accept all' }))

    expect(vi.mocked(acceptProposals).mock.calls).toEqual([
      [{ jobId: 'job', proposalIds: [1] }],
      [{ jobId: 'job', proposalIds: [1, 2] }],
    ])
    expect(rejectProposals).toHaveBeenCalledWith({ jobId: 'job', proposalIds: [2] })
  })

  it('shows the progress of a running check and what was dropped', async () => {
    vi.mocked(fetchChecks).mockResolvedValue(CHECKS)
    renderWithQueryClient(
      <>
        <CheckProgressLine jobId="job" scoreVersion={1} />
        <DroppedProposalsNote jobId="job" scoreVersion={1} />
      </>,
    )

    expect(await screen.findByRole('status')).toHaveTextContent('Checking: 1 of 3 bars done.')
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeEnabled()
    expect(screen.getByText(/1 proposal was dropped/)).toBeInTheDocument()
  })
})
