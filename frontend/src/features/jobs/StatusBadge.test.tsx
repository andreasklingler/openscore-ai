import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { StatusBadge } from './StatusBadge.tsx'

describe('StatusBadge', () => {
  it.each([
    ['transcribing', 'Reading pages', 'progress'],
    ['ready_for_review', 'Ready for review', 'waiting_for_user'],
    ['reviewed', 'Reviewed', 'done'],
    ['failed', 'Failed', 'failed'],
  ] as const)('shows a %s job in words with its tone', (jobState, words, tone) => {
    render(<StatusBadge jobState={jobState} />)

    expect(screen.getByText(words)).toHaveAttribute('data-tone', tone)
  })
})
