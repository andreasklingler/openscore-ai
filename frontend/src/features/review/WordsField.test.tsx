import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { WordsField } from './WordsField.tsx'

describe('WordsField', () => {
  it('saves the typed words without outer spaces on leaving the field', () => {
    const onChange = vi.fn()
    render(<WordsField words="rit." onChange={onChange} />)
    const field = screen.getByRole('textbox', { name: 'Words (Alt+Shift+T)' })

    fireEvent.change(field, { target: { value: '  a tempo ' } })
    fireEvent.blur(field)

    expect(onChange).toHaveBeenCalledWith('a tempo')
  })
})
