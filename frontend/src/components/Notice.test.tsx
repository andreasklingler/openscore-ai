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
})
