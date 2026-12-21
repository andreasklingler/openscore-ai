import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { samplePage } from '../../testing/sampleJobs.ts'
import { PageChip } from './PageChip.tsx'

describe('PageChip', () => {
  it.each([
    ['pending', 'Page 1: Waiting', 'waiting'],
    ['reading', 'Page 1: Reading', 'reading'],
    ['retry_queued', 'Page 1: Retry queued', 'reading'],
    ['ok', 'Page 1: Read', 'read'],
  ] as const)('shows a %s page in words with its tone', (status, words, tone) => {
    render(
      <ol>
        <PageChip page={samplePage({ status })} />
      </ol>,
    )

    expect(screen.getByText(words)).toHaveAttribute('data-tone', tone)
  })

  it('names why a page failed', () => {
    const page = samplePage({ page_number: 2, status: 'failed', failure_reason: 'invalid_output' })
    render(
      <ol>
        <PageChip page={page} />
      </ol>,
    )

    expect(screen.getByText('Page 2: Failed: the AI answer was not valid')).toHaveAttribute(
      'data-tone',
      'failed',
    )
  })
})
