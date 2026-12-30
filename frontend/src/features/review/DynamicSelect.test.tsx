import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { DynamicSelect } from './DynamicSelect.tsx'

describe('DynamicSelect', () => {
  it('passes on the picked dynamic, and none as null', async () => {
    const onChange = vi.fn()
    render(<DynamicSelect chosen="p" onChange={onChange} />)
    const list = screen.getByRole('combobox', { name: 'Dynamic' })

    await userEvent.selectOptions(list, 'mf')
    await userEvent.selectOptions(list, 'none')

    expect(onChange.mock.calls).toEqual([['mf'], [null]])
  })
})
