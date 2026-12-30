import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { DownloadPage } from './DownloadPage.tsx'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleReviewState } from '../../testing/sampleReview.ts'

const VOICES = [
  { part_id: 'P1', name: 'Soprano', shares_staff_with: null },
  { part_id: 'P2', name: 'Alto', shares_staff_with: null },
]

async function openVoiceSheets() {
  stubFetchByPath({
    '/api/v1/jobs/1/voices': { status: 200, body: VOICES },
    '/api/v1/jobs/1/review': { status: 200, body: sampleReviewState({ open_issues: [] }) },
  })
  renderWithQueryClient(<DownloadPage jobId="1" />)
  await userEvent.click(screen.getByRole('button', { name: 'Voice sheets' }))
  await screen.findByRole('checkbox', { name: 'Soprano' })
}

describe('DownloadPage voice sheets', () => {
  it('downloads the sheets of the ticked voices with the chosen options', async () => {
    await openVoiceSheets()

    await userEvent.click(screen.getByRole('checkbox', { name: 'Soprano' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Turn pages at a rest' }))

    expect(screen.getByRole('link', { name: 'Download voice sheets' })).toHaveAttribute(
      'href',
      '/api/v1/jobs/1/voice-sheets?combine_long_rests=true&turn_pages_at_rests=false' +
        '&put_shared_staff_on_one_sheet=false&part_id=P2',
    )
  })

  it('asks for a voice when none is ticked', async () => {
    await openVoiceSheets()

    await userEvent.click(screen.getByRole('checkbox', { name: 'Soprano' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Alto' }))

    expect(screen.getByText('Tick at least one voice.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Download voice sheets' })).not.toBeInTheDocument()
  })
})
