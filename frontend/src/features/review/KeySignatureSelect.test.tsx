import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { KeySignatureSelect } from './KeySignatureSelect.tsx'

describe('KeySignatureSelect', () => {
  it('shows the key in force and sends the chosen one', () => {
    const onChange = vi.fn()
    render(<KeySignatureSelect fifths={-1} onChange={onChange} />)
    const list = screen.getByRole('combobox')
    expect(list).toHaveDisplayValue('1 flat')

    fireEvent.change(list, { target: { value: '2' } })

    expect(onChange).toHaveBeenCalledWith(2)
  })
})
