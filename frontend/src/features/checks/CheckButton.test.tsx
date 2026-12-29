import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { estimateCheck, startCheck } from './checksApi.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { CheckButton } from './CheckButton.tsx'

vi.mock('./checksApi.ts')

const REVIEW = {
  scoreVersion: 1,
  aiRevision: '',
  isRechecking: false,
  isCheckingPartSheets: false,
}
const BUTTON = (
  <CheckButton
    jobId="job"
    review={REVIEW}
    barIndices={[2, 3]}
    partIds={[]}
    basis={{ kind: 'doubts' }}
  />
)

/** The button while the score is being checked, until "Finish checking" is pressed. */
function RecheckingButton() {
  const [isRechecking, setIsRechecking] = useState(true)
  return (
    <>
      <CheckButton
        jobId="job"
        review={{ ...REVIEW, isRechecking }}
        barIndices={[2, 3]}
        partIds={[]}
        basis={{ kind: 'doubts' }}
      />
      <button type="button" onClick={() => setIsRechecking(false)}>
        Finish checking
      </button>
    </>
  )
}

describe('CheckButton', () => {
  it('shows the cost before it starts the check', async () => {
    vi.mocked(estimateCheck).mockResolvedValue({
      bar_count: 2,
      cost_usd: 0.03,
      is_ai_enabled: true,
    })
    renderWithQueryClient(BUTTON)

    await userEvent.click(await screen.findByRole('button', { name: 'Check 2 bars (about $0.03)' }))

    expect(startCheck).toHaveBeenCalledWith({
      jobId: 'job',
      barIndices: [2, 3],
      partIds: [],
      basis: { kind: 'doubts' },
    })
  })

  it('asks again once the score has been checked', async () => {
    vi.mocked(estimateCheck).mockResolvedValue({ bar_count: 0, cost_usd: 0, is_ai_enabled: true })
    renderWithQueryClient(<RecheckingButton />)
    await screen.findByRole('button', { name: 'Nothing in doubt here' })
    vi.mocked(estimateCheck).mockResolvedValue({ bar_count: 1, cost_usd: 0, is_ai_enabled: true })

    await userEvent.click(screen.getByRole('button', { name: 'Finish checking' }))

    expect(await screen.findByRole('button', { name: /^Check 1 bar/ })).toBeEnabled()
  })

  it('cannot start where nothing is in doubt', async () => {
    vi.mocked(estimateCheck).mockResolvedValue({
      bar_count: 0,
      cost_usd: 0,
      is_ai_enabled: true,
    })
    renderWithQueryClient(BUTTON)

    expect(await screen.findByRole('button', { name: 'Nothing in doubt here' })).toBeDisabled()
  })

  it('compares the bars with a part sheet', async () => {
    vi.mocked(estimateCheck).mockResolvedValue({
      bar_count: 1,
      cost_usd: 0.01,
      is_ai_enabled: true,
    })
    renderWithQueryClient(
      <CheckButton
        jobId="job"
        review={REVIEW}
        barIndices={[2]}
        partIds={[]}
        basis={{ kind: 'sheet', sourceNumber: 2, name: 'bass.pdf' }}
      />,
    )
    const name = 'Compare 1 bar with bass.pdf (about $0.01)'

    await userEvent.click(await screen.findByRole('button', { name }))

    expect(startCheck).toHaveBeenCalledWith(
      expect.objectContaining({
        basis: { kind: 'sheet', sourceNumber: 2, name: 'bass.pdf' },
      }),
    )
  })
})
