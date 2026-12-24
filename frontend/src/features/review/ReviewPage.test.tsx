import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { type FakeRouteResponse, stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import { sampleIssue, sampleReviewState } from '../../testing/sampleReview.ts'
import { ReviewPage } from './ReviewPage.tsx'
import { REVIEW_POLL_INTERVAL_MILLISECONDS } from './useReviewData.ts'
import { renderMusicXmlAsSvgPages, ScoreRenderingError } from './verovioScoreRenderer.ts'

// Verovio itself is tested in verovioScoreRenderer.test.ts; here it draws a fixed SVG with the
// ids of a note and its measure.
vi.mock('./verovioScoreRenderer.ts', async (importOriginal) => {
  const originalModule = await importOriginal<typeof import('./verovioScoreRenderer.ts')>()
  return { ...originalModule, renderMusicXmlAsSvgPages: vi.fn() }
})

const DRAWN_SCORE_SVG = `<svg><g data-id="P1-pg1-m1" class="measure"><g data-id="P1-pg1-m1-v1-e2" class="note"></g></g><g data-id="P1-pg2-m2" class="measure"></g></svg>`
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

const NOTE_ISSUE = sampleIssue({
  issue_id: 'note-issue',
  level: 'element',
  target_id: 'P1-pg1-m1-v1-e2',
  page_number: 1,
  measure_index: 0,
  message: 'F#4 is not in C major.',
  box: { x0: 0.25, y0: 0.1, x1: 0.3, y1: 0.2 },
  suggested_action: 'fix',
  fix_description: 'Change to F4, quarter',
})

const MEASURE_ISSUE = sampleIssue({
  issue_id: 'measure-issue',
  level: 'measure',
  target_id: 'P1-pg2-m2',
  page_number: 2,
  measure_index: 1,
  message: 'Measure 2 is too short.',
  box: { x0: 0.5, y0: 0.6, x1: 0.9, y1: 0.7 },
  suggested_action: null,
  fix_description: null,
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

function reviewRoutes({
  job,
  reviewState,
}: {
  job: JobResponse
  reviewState: ReviewStateResponse
}): Record<string, FakeRouteResponse> {
  return {
    [`/api/v1/jobs/${job.id}`]: { status: 200, body: job },
    [`/api/v1/jobs/${job.id}/review`]: { status: 200, body: reviewState },
    [`/api/v1/jobs/${job.id}/score.musicxml?version=${reviewState.score_version}`]: {
      status: 200,
      text: MUSICXML,
    },
  }
}

function renderReviewPage({
  job = JOB,
  reviewState,
  renderingError,
}: {
  job?: JobResponse
  reviewState: ReviewStateResponse
  renderingError?: Error
}) {
  if (renderingError === undefined) {
    vi.mocked(renderMusicXmlAsSvgPages).mockResolvedValue([DRAWN_SCORE_SVG])
  } else {
    vi.mocked(renderMusicXmlAsSvgPages).mockRejectedValue(renderingError)
  }
  const fetchStub = stubFetchByPath(reviewRoutes({ job, reviewState }))
  renderWithQueryClient(<ReviewPage jobId={job.id} />)
  return fetchStub
}

function pageHighlight(): HTMLElement | null {
  return screen.queryByTestId('page-highlight')
}

async function findDrawnElement(elementId: string): Promise<Element> {
  const drawing = await screen.findByTestId('rendered-score')
  const drawnElement = drawing.querySelector(`[data-id="${elementId}"]`)
  if (drawnElement === null) {
    throw new Error(`The drawing has no element ${elementId}`)
  }
  return drawnElement
}

describe('ReviewPage', () => {
  it('shows the page image and the drawn score of the current version', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })

    expect(await screen.findByRole('heading', { name: 'Review waltz.pdf' })).toBeInTheDocument()
    const pageImage = screen.getByRole('img', { name: 'Page 1 of the uploaded sheet' })
    expect(pageImage).toHaveAttribute('src', `/api/v1/jobs/${JOB.id}/pages/1/image`)
    expect(await screen.findByTestId('rendered-score')).toBeInTheDocument()
    expect(renderMusicXmlAsSvgPages).toHaveBeenCalledWith(MUSICXML)
  })

  it('shows the page of the part sheet beside an issue that comes from it', async () => {
    const issue = {
      ...NOTE_ISSUE,
      part_sheet_place: {
        source_number: 2,
        file_name: 'soprano.pdf',
        page_number: 3,
        box: { x0: 0.1, y0: 0.1, x1: 0.2, y1: 0.2 },
      },
    }
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [issue] }) })

    const sheetImage = await screen.findByRole('img', {
      name: 'Page 3 of the part sheet soprano.pdf',
    })

    expect(sheetImage).toHaveAttribute('src', `/api/v1/jobs/${JOB.id}/part-sheets/2/pages/3/image`)
  })

  it('shows the title, composer and date read from the sheet under the heading', async () => {
    renderReviewPage({
      reviewState: sampleReviewState({
        open_issues: [NOTE_ISSUE],
        title: 'Ave verum',
        composer: '<b>Mozart</b>',
        date_text: 'Ostern 1891',
      }),
    })

    expect(await screen.findByText('Ave verum · <b>Mozart</b> · Ostern 1891')).toBeInTheDocument()
  })

  it('selects the first issue and shows its message and suggestion', async () => {
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE, MEASURE_ISSUE] }),
    })

    const currentIssue = await screen.findByRole('region', { name: 'Page 1, measure 1' })
    expect(within(currentIssue).getByText('F#4 is not in C major.')).toBeInTheDocument()
    expect(
      within(currentIssue).getByText('Suggested fix: Change to F4, quarter'),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '2 open issues' })).toBeInTheDocument()
  })

  it('highlights the box of the issue on the page image', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })

    await screen.findByRole('img', { name: 'Page 1 of the uploaded sheet' })
    const highlight = pageHighlight()
    expect(highlight).toHaveAttribute('data-kind', 'box')
    expect(highlight).toHaveStyle({ left: '25%', top: '10%' })
  })

  it('highlights the note of an element issue in the drawn score', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })

    const drawnNote = await findDrawnElement('P1-pg1-m1-v1-e2')
    expect(drawnNote).toHaveAttribute('data-highlighted', 'true')
  })

  it('says that a part sheet is still being checked', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ is_checking_part_sheets: true }) })

    expect(await screen.findByText(/checking a part sheet against the score/)).toBeInTheDocument()
  })

  it('marks an automatically corrected note in the drawn score and explains the colour', async () => {
    const user = userEvent.setup()
    renderReviewPage({
      reviewState: sampleReviewState({
        open_issues: [MEASURE_ISSUE],
        corrected_element_ids: ['P1-pg1-m1-v1-e2'],
      }),
    })

    const drawnNote = await findDrawnElement('P1-pg1-m1-v1-e2')
    expect(drawnNote).not.toHaveAttribute('data-corrected')
    await user.click(screen.getByRole('checkbox', { name: 'Show automatic changes' }))
    expect(drawnNote).toHaveAttribute('data-corrected', 'true')
    expect(screen.getByText(/corrected automatically\. Keep/)).toBeInTheDocument()
  })

  it('shows no correction mark without a corrected note', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [MEASURE_ISSUE] }) })

    const drawnNote = await findDrawnElement('P1-pg1-m1-v1-e2')
    expect(drawnNote).not.toHaveAttribute('data-corrected')
    expect(screen.queryByText(/corrected automatically\. Keep/)).not.toBeInTheDocument()
  })

  it('highlights the listed notes where the measure of another part is not drawn', async () => {
    const otherPartIssue = sampleIssue({
      ...MEASURE_ISSUE,
      target_id: 'P2-pg1-m1',
      highlight_element_ids: ['P1-pg1-m1-v1-e2'],
    })
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [otherPartIssue] }) })

    const drawnNote = await findDrawnElement('P1-pg1-m1-v1-e2')
    expect(drawnNote).toHaveAttribute('data-highlighted', 'true')
  })

  it('gives the drawn score the halo filter that the highlight style refers to', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })

    const drawing = await screen.findByTestId('rendered-score')
    expect(drawing.querySelector('filter#score-highlight-halo')).not.toBeNull()
  })

  it('shows the page and the measure of an issue the user selects', async () => {
    const user = userEvent.setup()
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE, MEASURE_ISSUE] }),
    })
    const issueList = await screen.findByRole('list', { name: 'Open issues' })

    await user.click(within(issueList).getByRole('button', { name: /Measure 2 is too short/ }))

    expect(screen.getByRole('img', { name: 'Page 2 of the uploaded sheet' })).toBeInTheDocument()
    expect(pageHighlight()).toHaveStyle({ left: '50%', top: '60%' })
    expect(await findDrawnElement('P1-pg2-m2')).toHaveAttribute('data-highlighted', 'true')
    expect(await findDrawnElement('P1-pg1-m1-v1-e2')).not.toHaveAttribute('data-highlighted')
    expect(
      within(issueList).getByRole('button', { name: /Measure 2 is too short/ }),
    ).toHaveAttribute('aria-current', 'true')
  })

  it('outlines the whole page and highlights nothing in the score for a page issue', async () => {
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [PAGE_ISSUE], failed_page_numbers: [2] }),
    })

    await screen.findByRole('img', { name: 'Page 2 of the uploaded sheet' })
    expect(pageHighlight()).toHaveAttribute('data-kind', 'whole_page')
    expect(screen.getByText('Suggested: read this page again.')).toBeInTheDocument()
    const drawing = await screen.findByTestId('rendered-score')
    expect(drawing.querySelector('[data-highlighted]')).toBeNull()
  })

  it('lets the user browse the pages and hides the highlight on other pages', async () => {
    const user = userEvent.setup()
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })
    await screen.findByRole('img', { name: 'Page 1 of the uploaded sheet' })
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Next page' }))

    expect(screen.getByRole('img', { name: 'Page 2 of the uploaded sheet' })).toBeInTheDocument()
    expect(screen.getByText('Page 2 of 2')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next page' })).toBeDisabled()
    expect(pageHighlight()).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Previous page' }))

    expect(screen.getByRole('img', { name: 'Page 1 of the uploaded sheet' })).toBeInTheDocument()
    expect(pageHighlight()).not.toBeNull()
  })

  it('says so when no issue is open', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [] }) })

    expect(
      await screen.findByText('No open issues left. Finish the review to make it final.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Page 1 of the uploaded sheet' })).toBeInTheDocument()
    expect(pageHighlight()).toBeNull()
  })

  it('shows the backend error when the review cannot be loaded', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB.id}`]: { status: 200, body: JOB },
      [`/api/v1/jobs/${JOB.id}/review`]: {
        status: 409,
        body: { error: { code: 'job_state_conflict', message: 'The job is still being read.' } },
      },
    })

    renderWithQueryClient(<ReviewPage jobId={JOB.id} />)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The review could not be loaded: The job is still being read.',
    )
  })

  it('says so when the score cannot be drawn', async () => {
    renderReviewPage({
      reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }),
      renderingError: new ScoreRenderingError(),
    })

    expect(await screen.findByRole('alert')).toHaveTextContent('The score could not be drawn.')
  })

  it('says which page is read again and shows the new version once the retry is done', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const retryingJob = sampleJob({
      ...JOB,
      state: 'retrying_page',
      pages: [
        samplePage({ page_number: 1, status: 'ok' }),
        samplePage({ page_number: 2, status: 'reading' }),
      ],
    })
    const retryingReviewState = sampleReviewState({
      job_state: 'retrying_page',
      score_version: 1,
      open_issues: [PAGE_ISSUE],
    })
    const finishedReviewState = sampleReviewState({ score_version: 2, open_issues: [] })
    const { responsesByPath } = renderReviewPage({
      job: retryingJob,
      reviewState: retryingReviewState,
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Page 2 is being read again.')

    responsesByPath.set(`/api/v1/jobs/${JOB.id}`, { status: 200, body: JOB })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/review`, {
      status: 200,
      body: finishedReviewState,
    })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/score.musicxml?version=2`, {
      status: 200,
      text: MUSICXML,
    })
    await vi.advanceTimersByTimeAsync(REVIEW_POLL_INTERVAL_MILLISECONDS)

    expect(
      await screen.findByText('No open issues left. Finish the review to make it final.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('scrolls the page image to the highlight once the image has loaded', async () => {
    const scrollIntoView = vi.spyOn(Element.prototype, 'scrollIntoView')
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })
    const pageImage = await screen.findByRole('img', { name: 'Page 1 of the uploaded sheet' })
    scrollIntoView.mockClear()

    fireEvent.load(pageImage)

    expect(scrollIntoView.mock.contexts).toContain(pageHighlight())
  })

  it('keeps the scroll position when a poll brings the same issue back', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const scrollIntoView = vi.spyOn(Element.prototype, 'scrollIntoView')
    const retryingJob = sampleJob({ ...JOB, state: 'retrying_page' })
    renderReviewPage({
      job: retryingJob,
      reviewState: sampleReviewState({ job_state: 'retrying_page', open_issues: [NOTE_ISSUE] }),
    })
    await screen.findByTestId('rendered-score')
    scrollIntoView.mockClear()

    await vi.advanceTimersByTimeAsync(REVIEW_POLL_INTERVAL_MILLISECONDS)

    expect(scrollIntoView).not.toHaveBeenCalled()
  })

  it('keeps the review on screen when a later poll fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const retryingJob = sampleJob({ ...JOB, state: 'retrying_page' })
    const { responsesByPath } = renderReviewPage({
      job: retryingJob,
      reviewState: sampleReviewState({ job_state: 'retrying_page', open_issues: [NOTE_ISSUE] }),
    })
    await screen.findByRole('list', { name: 'Open issues' })

    responsesByPath.set(`/api/v1/jobs/${JOB.id}/review`, {
      status: 500,
      body: { error: { code: 'internal_error', message: 'Failed.' } },
    })
    await vi.advanceTimersByTimeAsync(REVIEW_POLL_INTERVAL_MILLISECONDS)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The review could not be loaded: Failed.',
    )
    expect(screen.getByRole('list', { name: 'Open issues' })).toBeInTheDocument()
  })
})
