import { screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { App } from './App.tsx'
import { reviewPathOfJob } from './features/review/reviewPath.ts'
import { stubFetchByPath, stubFetchWithResponses } from './testing/fakeFetch.ts'
import { renderWithQueryClient } from './testing/renderWithQueryClient.tsx'
import { sampleJob } from './testing/sampleJobs.ts'
import { sampleReviewState } from './testing/sampleReview.ts'

describe('App', () => {
  it('shows the backend status, the upload form and the uploads', async () => {
    stubFetchWithResponses([{ status: 200, body: { jobs: [], status: 'ok' } }])

    renderWithQueryClient(<App />)

    expect(screen.getByRole('heading', { name: 'Upload a sheet' })).toBeInTheDocument()
    expect(await screen.findByText('No uploads yet.')).toBeInTheDocument()
    expect(await screen.findByText('ok')).toBeInTheDocument()
  })
})

describe('App on a review address', () => {
  afterEach(() => {
    window.history.pushState({}, '', '/')
  })

  it('shows the review screen of the job', async () => {
    const job = sampleJob({ upload_file_name: 'waltz.pdf', state: 'ready_for_review' })
    window.history.pushState({}, '', reviewPathOfJob(job.id))
    stubFetchByPath({
      [`/api/v1/jobs/${job.id}`]: { status: 200, body: job },
      [`/api/v1/jobs/${job.id}/review`]: {
        status: 200,
        body: sampleReviewState({ open_issues: [] }),
      },
      [`/api/v1/jobs/${job.id}/score.musicxml?version=1`]: { status: 200, text: '<x/>' },
    })

    renderWithQueryClient(<App />)

    expect(await screen.findByRole('heading', { name: 'Review waltz.pdf' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to uploads' })).toHaveAttribute('href', '/')
  })
})

describe('App start page', () => {
  it('shows the top bar outside the main area', async () => {
    stubFetchWithResponses([{ status: 200, body: { jobs: [], status: 'ok' } }])

    renderWithQueryClient(<App />)

    expect(screen.getByRole('banner')).toHaveTextContent('Backend status:')
    expect(screen.getByRole('main')).not.toContainElement(screen.getByRole('banner'))
    expect(screen.getByRole('heading', { level: 1, name: 'OpenScore AI' })).toBeInTheDocument()
    expect(await screen.findByText('No uploads yet.')).toBeInTheDocument()
  })
})
