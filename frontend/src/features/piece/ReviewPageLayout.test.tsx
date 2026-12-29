import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { sampleIssue, sampleReviewState } from '../../testing/sampleReview.ts'
import { ReviewPage } from './ReviewPage.tsx'
import { renderMusicXmlAsSvgPages } from '../review/verovioScoreRenderer.ts'

// The layout needs no real drawing; Verovio itself is tested in verovioScoreRenderer.test.ts.
vi.mock('../review/verovioScoreRenderer.ts', async (importOriginal) => {
  const originalModule = await importOriginal<typeof import('../review/verovioScoreRenderer.ts')>()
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

  it('names the current issue with a second-level heading and puts key hint in the side panel and downloads above the score', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: OPEN_ISSUES }) })

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Page 1, measure 1' }),
    ).toBeInTheDocument()
    const panel = screen.getByRole('complementary', { name: 'Piece' })
    expect(within(panel).getByText(/go to the next and previous issue/)).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Download' })).toBeInTheDocument()
    expect(within(panel).queryByRole('region', { name: 'Download' })).not.toBeInTheDocument()
  })

  it('names a page that will be missing beside the downloads', async () => {
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: OPEN_ISSUES, failed_page_numbers: [2] }),
    })

    expect(await screen.findByRole('region', { name: 'Download' })).toHaveTextContent(
      'Page 2 could not be read and will be missing from the export.',
    )
  })
})
