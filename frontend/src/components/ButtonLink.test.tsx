import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ButtonLink } from './ButtonLink.tsx'

describe('ButtonLink', () => {
  it('keeps the link role and its address', () => {
    render(
      <ButtonLink variant="primary" href="/jobs/1/review">
        Review
      </ButtonLink>,
    )

    expect(screen.getByRole('link', { name: 'Review' })).toHaveAttribute('href', '/jobs/1/review')
  })

  it('passes link attributes such as download through', () => {
    render(
      <ButtonLink variant="secondary" href="/api/jobs/1/export/midi" download>
        Download MIDI
      </ButtonLink>,
    )

    expect(screen.getByRole('link', { name: 'Download MIDI' })).toHaveAttribute('download')
  })
})
