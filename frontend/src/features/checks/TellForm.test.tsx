import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { estimateCheck, fetchChecks, startCheck } from './checksApi.ts'
import { TellForm } from './TellForm.tsx'

vi.mock('./checksApi.ts')

const REVIEW = {
  scoreVersion: 1,
  aiRevision: '',
  isRechecking: false,
  isCheckingPartSheets: false,
}

describe('TellForm', () => {
  it('sends which bars the selection repeats', async () => {
    vi.mocked(fetchChecks).mockResolvedValue({ progress: null, proposals: [], dropped_count: 0 })
    vi.mocked(estimateCheck).mockResolvedValue({ bar_count: 2, cost_usd: 0, is_ai_enabled: true })
    renderWithQueryClient(<TellForm jobId="job" review={REVIEW} barIndices={[8, 9]} partIds={[]} />)
    await userEvent.click(screen.getByRole('button', { name: 'Tell the AI' }))
    await userEvent.selectOptions(screen.getByLabelText('What you know'), 'repeat')

    await userEvent.type(screen.getByLabelText('From bar'), '3')
    await userEvent.click(await screen.findByRole('button', { name: /^Ask about 2 bars/ }))

    expect(startCheck).toHaveBeenCalledWith(
      expect.objectContaining({
        basis: {
          kind: 'fact',
          statement: 'The selected bars repeat the bars from bar 3 on.',
          sameAsBarIndex: 2,
        },
      }),
    )
  })
})
