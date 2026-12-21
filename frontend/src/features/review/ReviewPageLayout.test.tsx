import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { sampleIssue, sampleReviewState } from '../../testing/sampleReview.ts'
import { ReviewPage } from './ReviewPage.tsx'
import { REVIEW_POLL_INTERVAL_MILLISECONDS } from './useReviewData.ts'
import { renderMusicXmlAsSvgPages } from './verovioScoreRenderer.ts'

// The layout needs no real drawing; Verovio itself is tested in verovioScoreRenderer.test.ts.
vi.mock('./verovioScoreRenderer.ts', async (importOriginal) => {
  const originalModule = await importOriginal<typeof import('./verovioScoreRenderer.ts')>()
  return { ...originalModule, renderMusicXmlAsSvgPages: vi.fn() }
})

const JOB = sampleJob({ upload_file_name: 'waltz.pdf', state: 'ready_for_review' })

const OPEN_ISSUES = [
  sampleIssue({ issue_id: 'first', measure_index: 0 }),
  sampleIssue({ issue_id: 'second', measure_index: 1 }),
]

function renderReviewPage({
  job = JOB,
  reviewState,
}: {
  job?: JobResponse
  reviewState: ReviewStateResponse
}) {
  vi.mocked(renderMusicXmlAsSvgPages).mockResolvedValue(['<svg></svg>'])
  const fetchStub = stubFetchByPath({
    [`/api/v1/jobs/${job.id}`]: { status: 200, body: job },
    [`/api/v1/jobs/${job.id}/review`]: { status: 200, body: reviewState },
    [`/api/v1/jobs/${job.id}/score.musicxml?version=${reviewState.score_version}`]: {
      status: 200,
      text: '<score-partwise/>',
    },
  })
  renderWithQueryClient(<ReviewPage jobId={job.id} />)
  return fetchStub
}

describe('ReviewPage layout', () => {
  it('shows the back link and the decided issues in the top bar', async () => {
    renderReviewPage({
      reviewState: sampleReviewState({ decided_count: 1, open_issues: OPEN_ISSUES }),
    })

    const topBar = screen.getByRole('banner')
    expect(await within(topBar).findByText('1 of 3 issues decided')).toBeInTheDocument()
    expect(within(topBar).getByRole('link', { name: 'Back to uploads' })).toHaveAttribute(
      'href',
      '/',
    )
    expect(within(topBar).getByRole('link', { name: 'OpenScore AI' })).toHaveAttribute('href', '/')
  })

  it('shows no decided issues while the review is loading or could not be loaded', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB.id}`]: { status: 200, body: JOB },
      [`/api/v1/jobs/${JOB.id}/review`]: {
        status: 409,
        body: { error: { code: 'job_state_conflict', message: 'The job is still being read.' } },
      },
    })

    renderWithQueryClient(<ReviewPage jobId={JOB.id} />)

    expect(screen.queryByText(/issues decided/)).toBeNull()
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByText(/issues decided/)).toBeNull()
  })

  it('hides the decided issues once the review is finished', async () => {
    const reviewedJob = sampleJob({ upload_file_name: 'waltz.pdf', state: 'reviewed' })
    stubFetchByPath({ [`/api/v1/jobs/${reviewedJob.id}`]: { status: 200, body: reviewedJob } })

    renderWithQueryClient(<ReviewPage jobId={reviewedJob.id} />)

    expect(await screen.findByRole('list', { name: 'Downloads' })).toBeInTheDocument()
    expect(screen.queryByText(/issues decided/)).toBeNull()
  })

  it('hides the decided issues when a later poll fails, while the last workspace stays', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const retryingJob = sampleJob({ ...JOB, state: 'retrying_page' })
    const { responsesByPath } = renderReviewPage({
      job: retryingJob,
      reviewState: sampleReviewState({
        job_state: 'retrying_page',
        decided_count: 1,
        open_issues: OPEN_ISSUES,
      }),
    })
    expect(await screen.findByText('1 of 3 issues decided')).toBeInTheDocument()

    responsesByPath.set(`/api/v1/jobs/${JOB.id}/review`, {
      status: 500,
      body: { error: { code: 'internal_error', message: 'Failed.' } },
    })
    await vi.advanceTimersByTimeAsync(REVIEW_POLL_INTERVAL_MILLISECONDS)

    expect(await screen.findByRole('alert')).toHaveTextContent('The review could not be loaded')
    expect(screen.getByRole('list', { name: 'Open issues' })).toBeInTheDocument()
    expect(screen.queryByText(/issues decided/)).toBeNull()
  })

  it('names the current issue with a second-level heading and puts key hint and finish in the sidebar', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: OPEN_ISSUES }) })

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Page 1, measure 1' }),
    ).toBeInTheDocument()
    const issues = screen.getByRole('region', { name: 'Issues' })
    expect(within(issues).getByText(/go to the next and previous issue/)).toBeInTheDocument()
    expect(within(issues).getByRole('button', { name: 'Finish review' })).toBeInTheDocument()
  })

  it('shows neither a current issue nor key hints once no issue is open', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ decided_count: 2, open_issues: [] }) })

    expect(await screen.findByText('2 of 2 issues decided')).toBeInTheDocument()
    expect(
      screen.getByText('No open issues left. Finish the review to export the score.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/go to the next and previous issue/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Accept' })).toBeNull()
  })
})
