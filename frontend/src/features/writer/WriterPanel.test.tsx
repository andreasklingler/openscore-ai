import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { fetchWriter, saveWriter } from '../../api/writer.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { WriterPanel } from './WriterPanel.tsx'

vi.mock('../../api/writer.ts')

const HABIT = 'Notes just below the staff have been read one step too low.'

const OVERVIEW = {
  writer: 'Anna',
  checks_habits: true,
  known_writers: ['Anna'],
  habits: [HABIT],
}

describe('WriterPanel', () => {
  it('saves a new name', async () => {
    vi.mocked(fetchWriter).mockResolvedValue({ ...OVERVIEW, writer: null, habits: [] })
    vi.mocked(saveWriter).mockResolvedValue()
    renderWithQueryClient(<WriterPanel jobId="job" />)

    await userEvent.type(await screen.findByLabelText('Whose handwriting is this?'), 'Ben')
    await userEvent.click(screen.getByRole('button', { name: 'Save name' }))

    await waitFor(() => expect(saveWriter).toHaveBeenCalled())
    expect(vi.mocked(saveWriter).mock.calls[0]?.[0]).toEqual({
      jobId: 'job',
      writer: 'Ben',
      checksHabits: true,
    })
  })

  it('shows the habits and switches their check off', async () => {
    vi.mocked(fetchWriter).mockResolvedValue(OVERVIEW)
    vi.mocked(saveWriter).mockResolvedValue()
    renderWithQueryClient(<WriterPanel jobId="job" />)

    expect(await screen.findByText(HABIT)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox'))

    expect(vi.mocked(saveWriter).mock.lastCall?.[0]).toEqual({
      jobId: 'job',
      writer: 'Anna',
      checksHabits: false,
    })
  })
})
