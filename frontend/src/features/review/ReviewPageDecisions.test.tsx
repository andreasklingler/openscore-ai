import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { type FakeRouteResponse, stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import { sampleIssue, sampleReviewState } from '../../testing/sampleReview.ts'
import { ReviewPage } from './ReviewPage.tsx'
import { renderMusicXmlAsSvgPages } from './verovioScoreRenderer.ts'

// Verovio itself is tested in verovioScoreRenderer.test.ts.
vi.mock('./verovioScoreRenderer.ts', async (importOriginal) => {
  const originalModule = await importOriginal<typeof import('./verovioScoreRenderer.ts')>()
  return { ...originalModule, renderMusicXmlAsSvgPages: vi.fn() }
})

const MUSICXML = '<score-partwise/>'

const JOB = sampleJob({
  upload_file_name: 'waltz.pdf',
  state: 'ready_for_review',
  page_count: 2,
  pages: [
    samplePage({ page_number: 1, status: 'ok' }),
    samplePage({ page_number: 2, status: 'ok' }),
  ],
})
const JOB_WITH_A_FAILED_PAGE = sampleJob({
  ...JOB,
  pages: [
    samplePage({ page_number: 1, status: 'ok' }),
    samplePage({ page_number: 2, status: 'failed', failure_reason: 'invalid_output' }),
  ],
})

const FIX_ISSUE = sampleIssue({
  issue_id: 'fix-issue',
  level: 'element',
  page_number: 1,
  measure_index: 0,
  message: 'F#4 is not in C major.',
  suggested_action: 'fix',
  fix_description: 'Change to F4, quarter',
})
const NO_FIX_ISSUE = sampleIssue({
  issue_id: 'no-fix-issue',
  level: 'measure',
  target_id: 'P1-pg1-m2',
  page_number: 1,
  measure_index: 1,
  message: 'Measure 2 is too short.',
  suggested_action: null,
  fix_description: null,
})
const THIRD_ISSUE = sampleIssue({
  issue_id: 'third-issue',
  page_number: 1,
  measure_index: 2,
  message: 'G#4 is not in C major.',
})
const PAGE_ISSUE = sampleIssue({
  issue_id: 'page-issue',
  level: 'page',
  target_id: null,
  page_number: 2,
  measure_index: null,
  message: 'Page 2 could not be read.',
  box: null,
  suggested_action: 'retry_page',
  fix_description: null,
})

const DECISIONS_PATH = `/api/v1/jobs/${JOB.id}/decisions`
const REVIEW_PATH = `/api/v1/jobs/${JOB.id}/review`
const FINISH_PATH = `/api/v1/jobs/${JOB.id}/review/finish`
const RETRY_PAGE_2_PATH = `/api/v1/jobs/${JOB.id}/pages/2/retry`

function scoreRoutes(scoreVersions: readonly number[]): Record<string, FakeRouteResponse> {
  const routes: Record<string, FakeRouteResponse> = {}
  for (const scoreVersion of scoreVersions) {
    routes[`/api/v1/jobs/${JOB.id}/score.musicxml?version=${scoreVersion}`] = {
      status: 200,
      text: MUSICXML,
    }
  }
  return routes
}

function renderReviewPage({
  job = JOB,
  reviewState,
  extraRoutes = {},
}: {
  job?: JobResponse
  reviewState: ReviewStateResponse
  extraRoutes?: Record<string, FakeRouteResponse>
}) {
  const fetchStub = stubFetchByPath({
    [`/api/v1/jobs/${job.id}`]: { status: 200, body: job },
    [REVIEW_PATH]: { status: 200, body: reviewState },
    ...scoreRoutes([1, 2]),
    ...extraRoutes,
  })
  renderWithQueryClient(<ReviewPage jobId={job.id} />)
  return fetchStub
}

async function requestBodiesSentTo({
  fakeFetch,
  path,
}: {
  fakeFetch: ReturnType<typeof stubFetchByPath>['fakeFetch']
  path: string
}): Promise<unknown[]> {
  const requests = fakeFetch.mock.calls
    .map(([request]) => request)
    .filter((request) => new URL(request.url).pathname === path)
  return Promise.all(requests.map((request) => request.clone().text()))
}

function requestCountTo({
  fakeFetch,
  path,
}: {
  fakeFetch: ReturnType<typeof stubFetchByPath>['fakeFetch']
  path: string
}): number {
  return fakeFetch.mock.calls.filter(([request]) => new URL(request.url).pathname === path).length
}

async function findCurrentIssue(name: string): Promise<HTMLElement> {
  return screen.findByRole('region', { name })
}

describe('ReviewPage decisions', () => {
  beforeEach(() => {
    vi.mocked(renderMusicXmlAsSvgPages).mockResolvedValue(['<svg></svg>'])
  })

  it('accepts the suggested fix and selects the issue that followed it', async () => {
    const user = userEvent.setup()
    const reviewStateAfter = sampleReviewState({
      score_version: 2,
      open_issues: [NO_FIX_ISSUE, THIRD_ISSUE],
      decided_count: 1,
    })
    const { fakeFetch } = renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [FIX_ISSUE, NO_FIX_ISSUE, THIRD_ISSUE] }),
      extraRoutes: { [DECISIONS_PATH]: { status: 200, body: reviewStateAfter } },
    })
    const currentIssue = await findCurrentIssue('Page 1, measure 1')

    await user.click(within(currentIssue).getByRole('button', { name: 'Accept' }))

    expect(await findCurrentIssue('Page 1, measure 2')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '2 open issues' })).toBeInTheDocument()
    const sentBodies = await requestBodiesSentTo({ fakeFetch, path: DECISIONS_PATH })
    expect(sentBodies.map((body) => JSON.parse(String(body)))).toEqual([
      { issue_id: 'fix-issue', kind: 'accept', score_version: 1 },
    ])
  })

  it('shows one part, and selects the next issue of that part with N', async () => {
    const user = userEvent.setup()
    renderReviewPage({
      reviewState: sampleReviewState({
        open_issues: [
          { ...FIX_ISSUE, part_name: 'Soprano' },
          { ...NO_FIX_ISSUE, part_name: 'Alto' },
          { ...THIRD_ISSUE, part_name: 'Alto' },
        ],
      }),
    })
    await findCurrentIssue('Page 1, measure 1')

    await user.selectOptions(screen.getByRole('combobox', { name: 'Part' }), 'Alto')

    expect(await findCurrentIssue('Page 1, measure 2')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '2 of 3 open issues' })).toBeInTheDocument()
    await user.tab()
    await user.keyboard('n')
    expect(await findCurrentIssue('Page 1, measure 3')).toBeInTheDocument()
  })

  it('offers only keep for an issue without a suggested fix', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NO_FIX_ISSUE] }) })

    const currentIssue = await findCurrentIssue('Page 1, measure 2')

    expect(within(currentIssue).getByRole('button', { name: 'Keep' })).toBeEnabled()
    expect(within(currentIssue).queryByRole('button', { name: 'Accept' })).toBeNull()
    expect(within(currentIssue).queryByRole('button', { name: 'Retry page' })).toBeNull()
  })

  it('keeps the current issue with the K key', async () => {
    const user = userEvent.setup()
    const { fakeFetch } = renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [FIX_ISSUE, NO_FIX_ISSUE] }),
      extraRoutes: {
        [DECISIONS_PATH]: {
          status: 200,
          body: sampleReviewState({ open_issues: [NO_FIX_ISSUE], decided_count: 1 }),
        },
      },
    })
    await findCurrentIssue('Page 1, measure 1')

    await user.keyboard('k')

    expect(await findCurrentIssue('Page 1, measure 2')).toBeInTheDocument()
    const sentBodies = await requestBodiesSentTo({ fakeFetch, path: DECISIONS_PATH })
    expect(sentBodies.map((body) => JSON.parse(String(body)))).toEqual([
      { issue_id: 'fix-issue', kind: 'keep', score_version: 1 },
    ])
  })

  it('does not accept with the A key when the issue has no suggested fix', async () => {
    const user = userEvent.setup()
    const { fakeFetch } = renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [NO_FIX_ISSUE] }),
    })
    await findCurrentIssue('Page 1, measure 2')

    await user.keyboard('a')

    expect(requestCountTo({ fakeFetch, path: DECISIONS_PATH })).toBe(0)
  })

  it('goes to the next and previous issue with the N and P keys', async () => {
    const user = userEvent.setup()
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [FIX_ISSUE, NO_FIX_ISSUE, PAGE_ISSUE] }),
    })
    await findCurrentIssue('Page 1, measure 1')

    await user.keyboard('nnp')

    expect(await findCurrentIssue('Page 1, measure 2')).toBeInTheDocument()
  })

  it('stays at the last issue when N is pressed there', async () => {
    const user = userEvent.setup()
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [FIX_ISSUE, PAGE_ISSUE] }),
    })
    await findCurrentIssue('Page 1, measure 1')

    await user.keyboard('nn')

    expect(await findCurrentIssue('Page 2')).toBeInTheDocument()
  })

  it('retries a failed page and says the page is being read again', async () => {
    const user = userEvent.setup()
    const retryingJob = sampleJob({
      ...JOB,
      state: 'retrying_page',
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'retry_queued' }),
      ],
    })
    const { responsesByPath } = renderReviewPage({
      job: JOB_WITH_A_FAILED_PAGE,
      reviewState: sampleReviewState({ open_issues: [PAGE_ISSUE], failed_page_numbers: [2] }),
      extraRoutes: { [RETRY_PAGE_2_PATH]: { status: 202, body: retryingJob } },
    })
    const currentIssue = await findCurrentIssue('Page 2')
    expect(within(currentIssue).queryByRole('button', { name: 'Keep' })).toBeNull()
    responsesByPath.set(REVIEW_PATH, {
      status: 200,
      body: sampleReviewState({
        job_state: 'retrying_page',
        open_issues: [PAGE_ISSUE],
        failed_page_numbers: [2],
      }),
    })

    await user.click(within(currentIssue).getByRole('button', { name: 'Retry page' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Page 2 is being read again.')
    expect(screen.getByRole('button', { name: 'Retry page' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Finish review' })).toBeDisabled()
  })

  it('shows the error and loads the review again when the score has changed', async () => {
    const user = userEvent.setup()
    const { responsesByPath } = renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [FIX_ISSUE, NO_FIX_ISSUE] }),
      extraRoutes: {
        [DECISIONS_PATH]: {
          status: 409,
          body: {
            error: { code: 'score_version_conflict', message: 'The score has changed.' },
          },
        },
      },
    })
    const currentIssue = await findCurrentIssue('Page 1, measure 1')
    responsesByPath.set(REVIEW_PATH, {
      status: 200,
      body: sampleReviewState({ score_version: 2, open_issues: [NO_FIX_ISSUE] }),
    })

    await user.click(within(currentIssue).getByRole('button', { name: 'Accept' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The decision could not be saved: The score has changed.',
    )
    expect(await findCurrentIssue('Page 1, measure 2')).toBeInTheDocument()
  })

  it('finishes the review and shows the downloads', async () => {
    const user = userEvent.setup()
    const { fakeFetch } = renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [NO_FIX_ISSUE] }),
      extraRoutes: {
        [FINISH_PATH]: { status: 200, body: sampleJob({ ...JOB, state: 'reviewed' }) },
      },
    })

    await user.click(await screen.findByRole('button', { name: 'Finish review' }))

    const downloads = await screen.findByRole('list', { name: 'Downloads' })
    expect(within(downloads).getByRole('link', { name: 'Download MusicXML' })).toHaveAttribute(
      'href',
      `/api/v1/jobs/${JOB.id}/export/musicxml`,
    )
    expect(screen.getByText('The review is finished. Download the score:')).toBeInTheDocument()
    expect(requestCountTo({ fakeFetch, path: FINISH_PATH })).toBe(1)
  })

  it('offers the downloads before the review is finished, naming a failed page', async () => {
    renderReviewPage({
      job: JOB_WITH_A_FAILED_PAGE,
      reviewState: sampleReviewState({ open_issues: [PAGE_ISSUE], failed_page_numbers: [2] }),
    })

    const download = await screen.findByRole('region', { name: 'Download without finishing' })
    expect(within(download).getByRole('link', { name: 'Download MusicXML' })).toHaveAttribute(
      'href',
      `/api/v1/jobs/${JOB.id}/export/musicxml`,
    )
    expect(download).toHaveTextContent(
      'Page 2 could not be read and will be missing from the export.',
    )
    expect(screen.getByRole('button', { name: 'Finish review' })).toBeInTheDocument()
  })

  it('offers no downloads while a page is being read again', async () => {
    renderReviewPage({
      job: sampleJob({ ...JOB_WITH_A_FAILED_PAGE, state: 'retrying_page' }),
      reviewState: sampleReviewState({ job_state: 'retrying_page', open_issues: [PAGE_ISSUE] }),
    })

    expect(await screen.findByRole('button', { name: 'Finish review' })).toBeDisabled()
    expect(screen.queryByRole('list', { name: 'Downloads' })).not.toBeInTheDocument()
  })

  it('warns that a failed page will be missing before finishing', async () => {
    const user = userEvent.setup()
    const { fakeFetch } = renderReviewPage({
      job: JOB_WITH_A_FAILED_PAGE,
      reviewState: sampleReviewState({ open_issues: [PAGE_ISSUE], failed_page_numbers: [2] }),
      extraRoutes: {
        [FINISH_PATH]: { status: 200, body: sampleJob({ ...JOB, state: 'reviewed' }) },
      },
    })

    await user.click(await screen.findByRole('button', { name: 'Finish review' }))
    const confirmation = screen.getByRole('group', { name: 'Confirm finishing' })
    expect(confirmation).toHaveTextContent(
      'Page 2 could not be read and will be missing from the export.',
    )
    await user.click(within(confirmation).getByRole('button', { name: 'Cancel' }))
    expect(requestCountTo({ fakeFetch, path: FINISH_PATH })).toBe(0)

    await user.click(screen.getByRole('button', { name: 'Finish review' }))
    await user.click(screen.getByRole('button', { name: 'Finish anyway' }))

    expect(await screen.findByRole('list', { name: 'Downloads' })).toBeInTheDocument()
    expect(requestCountTo({ fakeFetch, path: FINISH_PATH })).toBe(1)
  })

  it('shows the downloads of a finished job, whose review the backend no longer answers', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB.id}`]: { status: 200, body: sampleJob({ ...JOB, state: 'reviewed' }) },
      [REVIEW_PATH]: {
        status: 409,
        body: { error: { code: 'job_state_conflict', message: 'The review is finished.' } },
      },
    })

    renderWithQueryClient(<ReviewPage jobId={JOB.id} />)

    expect(await screen.findByRole('list', { name: 'Downloads' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
