import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { DownloadPage } from './DownloadPage.tsx'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleReviewState } from '../../testing/sampleReview.ts'

const VOICES = [
  { part_id: 'P1', name: 'Soprano', shares_staff_with: null, can_change_instrument: true },
  { part_id: 'P2', name: 'Alto', shares_staff_with: null, can_change_instrument: true },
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

describe('DownloadPage instrument sheet', () => {
  it('adds the chosen voice and instrument to the download link', async () => {
    await openVoiceSheets()

    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Also write one voice for another instrument' }),
      'P2',
    )
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Instrument' }), 'cello')

    expect(screen.getByRole('link', { name: 'Download voice sheets' })).toHaveAttribute(
      'href',
      expect.stringContaining('&instrument_part_id=P2&instrument=cello'),
    )
  })
})

describe('DownloadPage transposing', () => {
  it('shows the new key and moves the downloaded files', async () => {
    stubFetchByPath({
      '/api/v1/jobs/1/voices': { status: 200, body: VOICES },
      '/api/v1/jobs/1/review': { status: 200, body: sampleReviewState({ open_issues: [] }) },
      '/api/v1/jobs/1/transposition?semitones=2': {
        status: 200,
        body: { key_before: -1, key_after: 1, warnings: [] },
      },
    })
    renderWithQueryClient(<DownloadPage jobId="1" />)

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Whole piece' }), '2')

    expect(await screen.findByText('Key: 1 flat becomes 1 sharp.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download PDF' })).toHaveAttribute(
      'href',
      '/api/v1/jobs/1/export/pdf?semitones=2',
    )
  })
})

describe('DownloadPage practice tracks', () => {
  it('asks for the sound in the chosen transposition', async () => {
    const lines = [{ part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [] }]
    const body = { quarter_notes_per_minute: 60, lines, measures: [], measure_element_ids: [] }
    const { fakeFetch } = stubFetchByPath({
      '/api/v1/jobs/1/playback': { status: 200, body },
      '/api/v1/jobs/1/playback?semitones=2': { status: 200, body },
    })
    vi.stubGlobal(
      'Worker',
      class extends EventTarget {
        postMessage(): void {}
        terminate(): void {}
      },
    )
    renderWithQueryClient(<DownloadPage jobId="1" />)

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Whole piece' }), '2')
    await userEvent.click(screen.getByRole('button', { name: 'Practice tracks' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Make practice tracks' }))

    await waitFor(() => {
      const requestedUrls = fakeFetch.mock.calls.map(([request]) => request.url)
      expect(requestedUrls).toContainEqual(expect.stringContaining('/playback?semitones=2'))
    })
  })

  it('offers a track for every voice of the piece', async () => {
    const lines = [{ part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [] }]
    stubFetchByPath({
      '/api/v1/jobs/1/playback': {
        status: 200,
        body: { quarter_notes_per_minute: 60, lines, measures: [], measure_element_ids: [] },
      },
    })
    renderWithQueryClient(<DownloadPage jobId="1" />)

    await userEvent.click(screen.getByRole('button', { name: 'Practice tracks' }))

    expect(await screen.findByRole('checkbox', { name: 'Soprano' })).toBeChecked()
  })
})
