import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { BarButtons } from './BarButtons.tsx'
import { barActionOfKey } from './barKeys.ts'

describe('BarButtons', () => {
  it('asks for what its button says', () => {
    const onChange = vi.fn()
    render(<BarButtons onChange={onChange} />)

    fireEvent.click(screen.getByRole('button', { name: 'Add a bar after' }))

    expect(onChange).toHaveBeenCalledWith('insert_after')
  })

  it("knows MuseScore's keys for bars", () => {
    expect(barActionOfKey('Insert')).toBe('insert_before')
    expect(barActionOfKey('Ctrl+Delete')).toBe('remove')
    expect(barActionOfKey('Delete')).toBeUndefined()
  })
})
