import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import { JobList } from './JobList.tsx'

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
    expect(screen.getByText('Counting pages…')).toBeInTheDocument()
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
    const readingJob = sampleJob({ state: 'transcribing' })
    const finishedJob = sampleJob({
      state: 'ready_for_review',
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'ok' }),
      ],
    })
    stubFetchWithResponses([
      { status: 200, body: { jobs: [readingJob] } },
      { status: 200, body: { jobs: [finishedJob] } },
    ])

    renderWithQueryClient(<JobList />)

    expect(await screen.findByText('Ready for review', {}, { timeout: 4000 })).toBeInTheDocument()
  })
})
