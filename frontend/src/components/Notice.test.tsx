import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Notice } from './Notice.tsx'

describe('Notice', () => {
  it('is an alert when the caller asks for one', () => {
    render(
      <Notice tone="error" role="alert">
        The upload failed.
      </Notice>,
    )

    expect(screen.getByRole('alert')).toHaveTextContent('The upload failed.')
  })

  it('is a status when the caller asks for one', () => {
    render(
      <Notice tone="info" role="status">
        Page 3 is being read again
      </Notice>,
    )

    expect(screen.getByRole('status')).toHaveTextContent('Page 3 is being read again')
  })

  it('is no live region without a role', () => {
    render(<Notice tone="warning">Open issues stay as transcribed.</Notice>)

    expect(screen.getByText('Open issues stay as transcribed.')).not.toHaveAttribute('role')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByRole('status')).toBeNull()
  })
})
