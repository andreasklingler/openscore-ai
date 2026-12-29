import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { SelectionBar } from './SelectionBar.tsx'

const SCORE_PARTS = [
  { part_id: 'P1', name: 'Soprano' },
  { part_id: 'P2', name: 'Alto' },
]

function Bar() {
  const [partIds, setPartIds] = useState<readonly string[]>([])
  return (
    <SelectionBar
      jobId="job"
      selection={{ anchorBar: 2, firstBar: 2, lastBar: 4 }}
      partIds={partIds}
      onChangePartIds={setPartIds}
      onClear={() => setPartIds([])}
    />
  )
}

describe('SelectionBar', () => {
  it('limits to a clicked part, adds more with Ctrl and takes them away again', async () => {
    stubFetchByPath({
      '/api/v1/jobs/job/part-sheets': {
        status: 200,
        body: { part_sheets: [], score_parts: SCORE_PARTS },
      },
    })
    const user = userEvent.setup()
    renderWithQueryClient(<Bar />)
    const soprano = await screen.findByRole('button', { name: 'Soprano' })
    const alto = screen.getByRole('button', { name: 'Alto' })

    await user.click(soprano)
    await user.keyboard('{Control>}')
    await user.click(alto)

    expect(soprano).toHaveAttribute('aria-pressed', 'true')
    expect(alto).toHaveAttribute('aria-pressed', 'true')
    await user.click(soprano)
    await user.keyboard('{/Control}')
    expect(soprano).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByRole('region', { name: 'Selection' })).toHaveTextContent('Bars 3–5only')

    await user.click(screen.getByRole('button', { name: 'Clear' }))

    expect(screen.getByRole('region', { name: 'Selection' })).toHaveTextContent('all voices')
  })
})
