import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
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
})

describe('JobList download links', () => {
  it('offers a read job as MusicXML, MIDI and PDF downloads', async () => {
    const job = sampleJob({ state: 'ready_for_review' })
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
})
