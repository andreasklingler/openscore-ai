import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import { formatUploadTime } from './jobCardText.ts'
import { JobList } from './JobList.tsx'
import { JOB_POLL_INTERVAL_MILLISECONDS } from './useJobs.ts'

describe('JobList', () => {
  it('shows each job with its state and page progress', async () => {
    const job = sampleJob({ upload_file_name: 'waltz.pdf', state: 'transcribing' })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    const jobList = await screen.findByRole('list', { name: 'Uploads' })
    expect(within(jobList).getByText('waltz.pdf')).toBeInTheDocument()
    expect(within(jobList).getByText('Reading pages')).toBeInTheDocument()
    expect(within(jobList).getByText('1 of 2 pages done')).toBeInTheDocument()
  })

  it('shows what the AI reading cost', async () => {
    const job = sampleJob({
      ai_usage: { input_tokens: 8006, output_tokens: 20973, cost_usd: 0.2257 },
    })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    expect(
      await screen.findByText(
        'AI reading cost: about $0.23 · 8,006 input and 20,973 output tokens',
      ),
    ).toBeInTheDocument()
  })

  it('shows the status of every page', async () => {
    const job = sampleJob({
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'failed', failure_reason: 'output_truncated' }),
      ],
    })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    const pageList = await screen.findByRole('list', { name: 'Pages' })
    expect(within(pageList).getByText('Page 1: Read')).toBeInTheDocument()
    expect(
      within(pageList).getByText('Page 2: Failed: the AI answer was cut off'),
    ).toBeInTheDocument()
  })

  it('explains why a job failed', async () => {
    const job = sampleJob({
      state: 'failed',
      failure_reason: 'pdf_unreadable',
      page_count: null,
      pages: [],
    })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    expect(await screen.findByText('The PDF could not be read.')).toBeInTheDocument()
    expect(screen.queryByText('Counting pages…')).not.toBeInTheDocument()
  })

  it('says the pages are being counted while the PDF is prepared', async () => {
    const job = sampleJob({ state: 'preparing', page_count: null, pages: [] })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    expect(await screen.findByText('Counting pages…')).toBeInTheDocument()
  })

  it('says so when there are no uploads', async () => {
    stubFetchWithResponses([{ status: 200, body: { jobs: [] } }])

    renderWithQueryClient(<JobList />)

    expect(await screen.findByText('No uploads yet.')).toBeInTheDocument()
  })

  it('shows an error when the jobs cannot be loaded', async () => {
    stubFetchWithResponses([
      { status: 500, body: { error: { code: 'internal_error', message: 'Failed.' } } },
    ])

    renderWithQueryClient(<JobList />)

    expect(await screen.findByRole('alert')).toHaveTextContent('The uploads could not be loaded.')
  })

  it('fetches the jobs again while a job is in progress', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const readingJob = sampleJob({ state: 'transcribing' })
    const finishedJob = sampleJob({ state: 'ready_for_review' })
    stubFetchWithResponses([
      { status: 200, body: { jobs: [readingJob] } },
      { status: 200, body: { jobs: [finishedJob] } },
    ])
    renderWithQueryClient(<JobList />)
    await screen.findByText('Reading pages')

    await vi.advanceTimersByTimeAsync(JOB_POLL_INTERVAL_MILLISECONDS)

    expect(await screen.findByText('Ready for review')).toBeInTheDocument()
  })

  it('stops fetching once no job is in progress', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const finishedJob = sampleJob({ state: 'ready_for_review' })
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: { jobs: [finishedJob] } }])
    renderWithQueryClient(<JobList />)
    await screen.findByText('Ready for review')

    await vi.advanceTimersByTimeAsync(3 * JOB_POLL_INTERVAL_MILLISECONDS)

    expect(fakeFetch).toHaveBeenCalledTimes(1)
  })

  it('keeps the last list when a later fetch fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const readingJob = sampleJob({ upload_file_name: 'waltz.pdf', state: 'transcribing' })
    stubFetchWithResponses([
      { status: 200, body: { jobs: [readingJob] } },
      { status: 500, body: { error: { code: 'internal_error', message: 'Failed.' } } },
    ])
    renderWithQueryClient(<JobList />)
    await screen.findByText('waltz.pdf')

    await vi.advanceTimersByTimeAsync(JOB_POLL_INTERVAL_MILLISECONDS)

    expect(await screen.findByRole('alert')).toHaveTextContent('The uploads could not be loaded.')
    expect(screen.getByText('waltz.pdf')).toBeInTheDocument()
  })
})

describe('JobList review links', () => {
  it.each(['ready_for_review', 'retrying_page'] as const)(
    'links a %s job to its review screen',
    async (state) => {
      const job = sampleJob({ state })
      stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

      renderWithQueryClient(<JobList />)

      expect(await screen.findByRole('link', { name: 'Review' })).toHaveAttribute(
        'href',
        `/jobs/${job.id}/review`,
      )
    },
  )

  it.each(['transcribing', 'reviewed', 'failed'] as const)(
    'offers no review link for a %s job',
    async (state) => {
      const job = sampleJob({ state })
      stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

      renderWithQueryClient(<JobList />)

      await screen.findByRole('list', { name: 'Uploads' })
      expect(screen.queryByRole('link', { name: 'Review' })).not.toBeInTheDocument()
    },
  )
})

describe('JobList download links', () => {
  it('offers a reviewed job as MusicXML, MIDI and PDF downloads', async () => {
    const job = sampleJob({ state: 'reviewed' })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    const downloads = await screen.findByRole('list', { name: 'Downloads' })
    const musicXmlLink = within(downloads).getByRole('link', { name: 'Download MusicXML' })
    expect(musicXmlLink).toHaveAttribute('href', `/api/v1/jobs/${job.id}/export/musicxml`)
    expect(musicXmlLink).toHaveAttribute('download')
    const midiLink = within(downloads).getByRole('link', { name: 'Download MIDI' })
    expect(midiLink).toHaveAttribute('href', `/api/v1/jobs/${job.id}/export/midi`)
    expect(midiLink).toHaveAttribute('download')
    const pdfLink = within(downloads).getByRole('link', { name: 'Download PDF' })
    expect(pdfLink).toHaveAttribute('href', `/api/v1/jobs/${job.id}/export/pdf`)
    expect(pdfLink).toHaveAttribute('download')
  })

  it('offers the downloads beside the review link before the review is finished', async () => {
    const job = sampleJob({ state: 'ready_for_review' })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    const downloads = await screen.findByRole('list', { name: 'Downloads' })
    expect(within(downloads).getByRole('link', { name: 'Download MusicXML' })).toHaveAttribute(
      'href',
      `/api/v1/jobs/${job.id}/export/musicxml`,
    )
    expect(screen.getByRole('link', { name: 'Review' })).toBeInTheDocument()
  })

  it.each(['transcribing', 'retrying_page', 'failed'] as const)(
    'offers no downloads for a %s job',
    async (state) => {
      const job = sampleJob({ state })
      stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

      renderWithQueryClient(<JobList />)

      await screen.findByRole('list', { name: 'Uploads' })
      expect(screen.queryByRole('list', { name: 'Downloads' })).not.toBeInTheDocument()
    },
  )
})

describe('JobList cards', () => {
  it('shows the page count and upload time under the file name', async () => {
    const job = sampleJob({ page_count: 2, created_at: '2026-12-20T12:00:00Z' })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    expect(
      await screen.findByText(`2 pages · uploaded ${formatUploadTime(job.created_at)}`),
    ).toBeInTheDocument()
  })

  it('shows no progress text once the job is no longer in progress', async () => {
    const job = sampleJob({ state: 'ready_for_review' })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    await screen.findByText('Ready for review')
    expect(screen.queryByText(/pages done/)).not.toBeInTheDocument()
  })

  it('shows a failed job without its pages', async () => {
    const job = sampleJob({
      state: 'failed',
      failure_reason: 'all_pages_failed',
      pages: [samplePage({ page_number: 1, status: 'failed', failure_reason: 'refused' })],
    })
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    renderWithQueryClient(<JobList />)

    expect(await screen.findByText('No page could be read.')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Pages' })).not.toBeInTheDocument()
  })
})
