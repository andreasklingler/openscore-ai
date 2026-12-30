import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { TimeSignatureField } from './TimeSignatureField.tsx'

function typeTime(typed: string) {
  const onChange = vi.fn()
  render(<TimeSignatureField timeSignature={{ beats: 4, beat_unit: 4 }} onChange={onChange} />)
  const field = screen.getByRole('textbox')
  fireEvent.change(field, { target: { value: typed } })
  fireEvent.blur(field)
  return { onChange, field }
}

describe('TimeSignatureField', () => {
  it('sends a new time signature', () => {
    const { onChange } = typeTime('3 / 8')

    expect(onChange).toHaveBeenCalledWith({ beats: 3, beat_unit: 8 })
  })

  it('sends the shown one on Enter, for a part that differs', () => {
    const onChange = vi.fn()
    render(<TimeSignatureField timeSignature={{ beats: 4, beat_unit: 4 }} onChange={onChange} />)

    fireEvent.submit(screen.getByRole('textbox'))

    expect(onChange).toHaveBeenCalledWith({ beats: 4, beat_unit: 4 })
  })

  it('keeps the old one for something that is none', () => {
    const { onChange, field } = typeTime('3/5')

    expect(onChange).not.toHaveBeenCalled()
    expect(field).toHaveValue('4/4')
  })
})
