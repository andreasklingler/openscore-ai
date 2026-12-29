import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { estimateCheck, startCheck } from '../../api/checks.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { CheckButton } from './CheckButton.tsx'

vi.mock('../../api/checks.ts')

const BUTTON = <CheckButton jobId="job" scoreVersion={1} barIndices={[2, 3]} partIds={[]} />

describe('CheckButton', () => {
  it('shows the cost before it starts the check', async () => {
    vi.mocked(estimateCheck).mockResolvedValue({
      bar_count: 2,
      cost_usd: 0.03,
      is_ai_enabled: true,
    })
    renderWithQueryClient(BUTTON)

    await userEvent.click(await screen.findByRole('button', { name: 'Check 2 bars (about $0.03)' }))

    expect(startCheck).toHaveBeenCalledWith({ jobId: 'job', barIndices: [2, 3], partIds: [] })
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
})
