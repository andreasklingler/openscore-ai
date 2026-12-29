import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { TabbedPanel } from './TabbedPanel.tsx'

function renderPanel() {
  render(
    <TabbedPanel
      label="Piece"
      tabs={[
        { name: 'Doubts', content: <p>two doubts</p> },
        { name: 'History', content: <p>one change</p> },
      ]}
      footer={<p>about $0.20</p>}
    />,
  )
}

describe('TabbedPanel', () => {
  it('shows one tab at a time, the first one at the start', async () => {
    renderPanel()

    expect(screen.getByText('two doubts')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'History' }))

    expect(screen.getByRole('tabpanel', { name: 'History' })).toHaveTextContent('one change')
    expect(screen.queryByText('two doubts')).not.toBeInTheDocument()
    expect(screen.getByText('about $0.20')).toBeInTheDocument()
  })

  it('can be closed and shown again', async () => {
    renderPanel()

    await userEvent.click(screen.getByRole('button', { name: 'Close panel' }))
    expect(screen.queryByRole('complementary', { name: 'Piece' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show panel' }))

    expect(screen.getByRole('complementary', { name: 'Piece' })).toBeInTheDocument()
  })
})
