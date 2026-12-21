import { render, screen } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Button } from './Button.tsx'

describe('Button', () => {
  it('is a plain button unless told otherwise, so it never submits a form by accident', () => {
    render(<Button variant="primary">Upload</Button>)

    expect(screen.getByRole('button', { name: 'Upload' })).toHaveAttribute('type', 'button')
  })

  it('keeps a submit type when asked for one', () => {
    render(
      <Button variant="primary" type="submit">
        Upload
      </Button>,
    )

    expect(screen.getByRole('button', { name: 'Upload' })).toHaveAttribute('type', 'submit')
  })

  it('calls its click handler', async () => {
    const onClick = vi.fn()
    const user = userEvent.setup()
    render(
      <Button variant="secondary" onClick={onClick}>
        Keep
      </Button>,
    )

    await user.click(screen.getByRole('button', { name: 'Keep' }))

    expect(onClick).toHaveBeenCalledOnce()
  })

  it('does not react to clicks while disabled', async () => {
    const onClick = vi.fn()
    const user = userEvent.setup()
    render(
      <Button variant="primary" disabled onClick={onClick}>
        Accept
      </Button>,
    )

    await user.click(screen.getByRole('button', { name: 'Accept' }))

    expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
    expect(onClick).not.toHaveBeenCalled()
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

  it('has no shortcut attribute or key hint without a shortcut key', () => {
    render(<Button variant="secondary">Finish review</Button>)

    const finishButton = screen.getByRole('button', { name: 'Finish review' })
    expect(finishButton).not.toHaveAttribute('aria-keyshortcuts')
    expect(finishButton.querySelector('kbd')).toBeNull()
  })
})
