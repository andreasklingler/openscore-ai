import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { endingNumbersOf } from './endingNumbers.ts'
import { RepeatFields } from './RepeatFields.tsx'

const NO_SIGNS = { starts_repeat: false, ends_repeat: false, ending_numbers: [] }

describe('RepeatFields', () => {
  it('passes on a ticked repeat end', async () => {
    const onChange = vi.fn()
    render(<RepeatFields signs={NO_SIGNS} onChange={onChange} />)

    await userEvent.click(screen.getByRole('checkbox', { name: 'Repeat ends after this bar' }))

    expect(onChange).toHaveBeenCalledWith({ ...NO_SIGNS, ends_repeat: true })
  })

  it('passes on the typed ending on Enter', async () => {
    const onChange = vi.fn()
    render(<RepeatFields signs={NO_SIGNS} onChange={onChange} />)

    await userEvent.type(screen.getByRole('textbox', { name: /Ending/ }), '2, 1{Enter}')

    expect(onChange).toHaveBeenCalledWith({ ...NO_SIGNS, ending_numbers: [1, 2] })
  })
})

describe('endingNumbersOf', () => {
  it.each([
    { typed: '', numbers: [] },
    { typed: '1.', numbers: [1] },
    { typed: '3 2 2', numbers: [2, 3] },
    { typed: '9', numbers: null },
    { typed: 'first', numbers: null },
  ])('reads "$typed"', ({ typed, numbers }) => {
    expect(endingNumbersOf(typed)).toEqual(numbers)
  })
})
