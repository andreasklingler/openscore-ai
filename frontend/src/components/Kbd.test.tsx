import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Kbd } from './Kbd.tsx'

describe('Kbd', () => {
  it('shows the key in a kbd element', () => {
    render(<Kbd>N</Kbd>)

    expect(screen.getByText('N').tagName).toBe('KBD')
  })

  it('can be hidden from screen readers', () => {
    render(<Kbd aria-hidden="true">P</Kbd>)

    expect(screen.getByText('P')).toHaveAttribute('aria-hidden', 'true')
  })
})
