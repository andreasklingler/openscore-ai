import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { TabbedPanel } from './TabbedPanel.tsx'

function Panel() {
  const [view, setView] = useState({ tabName: 'Doubts', isOpen: true })
  return (
    <TabbedPanel
      label="Piece"
      view={view}
      onChangeView={setView}
      tabs={[
        { name: 'Doubts', content: <input aria-label="kept text" /> },
        { name: 'History', content: <p>one change</p> },
      ]}
      footer={<p>about $0.20</p>}
    />
  )
}

describe('TabbedPanel', () => {
  it('shows one tab at a time and keeps what was written on the others', async () => {
    render(<Panel />)

    await userEvent.type(screen.getByRole('textbox', { name: 'kept text' }), 'half')
    await userEvent.click(screen.getByRole('tab', { name: 'History' }))

    expect(screen.getByRole('tabpanel', { name: 'History' })).toHaveTextContent('one change')
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.getByText('about $0.20')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Doubts' }))
    expect(screen.getByRole('textbox', { name: 'kept text' })).toHaveValue('half')
  })

  it('can be closed and shown again', async () => {
    render(<Panel />)

    await userEvent.click(screen.getByRole('button', { name: 'Close panel' }))
    expect(screen.queryByRole('complementary', { name: 'Piece' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show panel' }))

    expect(screen.getByRole('complementary', { name: 'Piece' })).toBeInTheDocument()
  })
})
