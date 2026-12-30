import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { VerseFields } from './VerseFields.tsx'

describe('VerseFields', () => {
  it('shows one field for a note with one verse', () => {
    render(<VerseFields verseCount={1} syllableOf={() => 'Ky-'} onChange={vi.fn()} />)

    expect(screen.getAllByRole('textbox')).toHaveLength(1)
  })

  it('adds the next verse with Down, saving what was typed, and goes back with Up', async () => {
    const onChange = vi.fn()
    render(<VerseFields verseCount={1} syllableOf={() => ''} onChange={onChange} />)
    const first = screen.getByRole('textbox', { name: /Syllable/ })

    await userEvent.type(first, 'lux{ArrowDown}')

    expect(screen.getByRole('textbox', { name: 'Verse 2' })).toHaveFocus()
    expect(onChange).toHaveBeenCalledWith({ verseNumber: 1, syllable: 'lux' })
    await userEvent.keyboard('{ArrowUp}')
    expect(first).toHaveFocus()
  })
})
