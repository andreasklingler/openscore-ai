import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Button } from './Button.tsx'

describe('Button', () => {
  it('is a plain button unless told otherwise, so it never submits a form by accident', () => {
    render(<Button variant="primary">Upload</Button>)

    expect(screen.getByRole('button', { name: 'Upload' })).toHaveAttribute('type', 'button')
  })

  it('shows its shortcut key without adding it to the accessible name', () => {
    render(
      <Button variant="primary" shortcutKey="A">
        Accept
      </Button>,
    )

    const acceptButton = screen.getByRole('button', { name: 'Accept' })
    expect(acceptButton).toHaveAttribute('aria-keyshortcuts', 'A')
    const keyHint = acceptButton.querySelector('kbd')
    expect(keyHint).toHaveTextContent('A')
    expect(keyHint).toHaveAttribute('aria-hidden', 'true')
  })
})
