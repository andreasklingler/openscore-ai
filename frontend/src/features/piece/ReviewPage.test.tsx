import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { type FakeRouteResponse, stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob, samplePage } from '../../testing/sampleJobs.ts'
import { sampleIssue, sampleReviewState } from '../../testing/sampleReview.ts'
import { ReviewPage } from './ReviewPage.tsx'
import { REVIEW_POLL_INTERVAL_MILLISECONDS } from '../review/useReviewData.ts'
import { renderMusicXmlAsSvgPages, ScoreRenderingError } from '../review/verovioScoreRenderer.ts'

// Verovio itself is tested in verovioScoreRenderer.test.ts; here it draws a fixed SVG with the
// ids of a note and its measure.
vi.mock('../review/verovioScoreRenderer.ts', async (importOriginal) => {
  const originalModule = await importOriginal<typeof import('../review/verovioScoreRenderer.ts')>()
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

const NOTE_PLACE = {
  element_id: 'P1-pg1-m1-v1-e2',
  page_number: 1,
  bar_box: { x0: 0.2, y0: 0.1, x1: 0.6, y1: 0.3 },
  note_box: { x0: 0.25, y0: 0.15, x1: 0.3, y1: 0.2 },
  reading: {
    kind: 'note',
    pitch: { step: 'G', alteration: 0, octave: 4 },
    duration: { note_value: 'quarter', dots: 0, tuplet: null },
    tied_to_next: false,
  },
  key_alterations: { C: 0, D: 0, E: 0, F: 1, G: 0, A: 0, B: 0 },
  staff_bar_id: 'P1-pg1-m1-s1',
  onset: 0.25,
  is_in_chord: false,
  is_tied: false,
  is_tied_over_bar_line: false,
  next_element_ids: [],
  syllable: '',
  further_syllables: [],
  dynamic: null,
  words: '',
  repeat_marks: { starts_repeat: false, ends_repeat: false, ending_numbers: [] },
  time_signature: null,
  key_fifths: null,
  spanners: [],
  articulations: [],
}

function noteIn(drawnScore: HTMLElement): Element {
  const note = drawnScore.querySelector('g.note')
  if (note === null) {
    throw new Error('the drawn score has no note')
  }
  return note
}

function drawnBarsOf(drawnScore: HTMLElement): { firstBar: Element; secondBar: Element } {
  const [firstBar, secondBar] = drawnScore.querySelectorAll('g.measure')
  if (firstBar === undefined || secondBar === undefined) {
    throw new Error('the drawn score has two bars')
  }
  return { firstBar, secondBar }
}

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
    [`/api/v1/jobs/${job.id}/note-places?version=${reviewState.score_version}`]: {
      status: 200,
      body: { notes: [NOTE_PLACE] },
    },
    [`/api/v1/jobs/${job.id}/note-corrections`]: { status: 200, body: {} },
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

  it('marks an automatically corrected note in the drawn score and explains the colour', async () => {
    const user = userEvent.setup()
    renderReviewPage({
      reviewState: sampleReviewState({
        open_issues: [MEASURE_ISSUE],
        corrected_element_ids: ['P1-pg1-m1-v1-e2'],
      }),
    })

    const drawnNote = await findDrawnElement('P1-pg1-m1-v1-e2')
    expect(drawnNote).toHaveAttribute('data-corrected', 'true')
    expect(screen.getByText(/corrected automatically\. Keep/)).toBeInTheDocument()
    await user.click(screen.getByRole('checkbox', { name: 'Show automatic changes' }))
    expect(drawnNote).not.toHaveAttribute('data-corrected')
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

  it('shows the scan and the reason when a note is pointed at', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })
    const drawnScore = await screen.findByTestId('rendered-score')

    await userEvent.hover(noteIn(drawnScore))

    const noteBox = await screen.findByRole('dialog', { name: 'Note on scan' })
    expect(within(noteBox).getByRole('img')).toHaveAttribute(
      'src',
      `/api/v1/jobs/${JOB.id}/pages/1/image`,
    )
    expect(noteBox).toHaveTextContent('F#4 is not in C major.')
  })

  it('keeps a clicked note box until a click elsewhere or Escape', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [NOTE_ISSUE] }) })
    const drawnScore = await screen.findByTestId('rendered-score')

    await userEvent.click(noteIn(drawnScore))
    await userEvent.unhover(noteIn(drawnScore))
    expect(screen.getByRole('dialog', { name: 'Note on scan' })).toBeInTheDocument()

    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    await userEvent.click(noteIn(drawnScore))
    await userEvent.click(screen.getByRole('heading', { name: 'Transcribed score' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('changes a clicked note with the keyboard and saves it', async () => {
    const reviewState = sampleReviewState({ open_issues: [NOTE_ISSUE] })
    const { fakeFetch } = renderReviewPage({ reviewState })
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    expect(await screen.findByText('G4, quarter')).toBeInTheDocument()

    await userEvent.keyboard('{ArrowDown}')

    // The key signature has an F sharp.
    expect(screen.getByText('F♯4, quarter')).toBeInTheDocument()
    const savedTo = `/api/v1/jobs/${JOB.id}/note-corrections`
    await vi.waitFor(() =>
      expect(fakeFetch.mock.calls.map(([request]) => new URL(request.url).pathname)).toContain(
        savedTo,
      ),
    )
  })

  it('keeps a doubtful note as read with Enter and locks it', async () => {
    const reviewState = sampleReviewState({ open_issues: [NOTE_ISSUE] })
    const { fakeFetch, responsesByPath } = renderReviewPage({ reviewState })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/decisions`, { status: 200, body: reviewState })
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    await screen.findByText('G4, quarter')

    await userEvent.keyboard('{Enter}')

    const sentPaths = () => fakeFetch.mock.calls.map(([request]) => new URL(request.url).pathname)
    await vi.waitFor(() => expect(sentPaths()).toContain(`/api/v1/jobs/${JOB.id}/note-corrections`))
    expect(sentPaths()).toContain(`/api/v1/jobs/${JOB.id}/decisions`)
  })

  it('marks a note as a mistake of the sheet and keeps the keys working', async () => {
    const { fakeFetch, responsesByPath } = renderReviewPage({ reviewState: sampleReviewState() })
    // The mark is answered, but the list of marks does not show it yet.
    const noMarks = { status: 200, body: { element_ids: [] } }
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/sheet-mistakes`, noMarks)
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    const tick = await screen.findByRole('checkbox', { name: /sheet is wrong here/ })

    await userEvent.click(tick)

    expect(document.activeElement).toBe(document.body)
    const sentPaths = () => fakeFetch.mock.calls.map(([request]) => new URL(request.url).pathname)
    await vi.waitFor(() => expect(sentPaths()).toContain(`/api/v1/jobs/${JOB.id}/sheet-mistakes`))
    expect(tick).toBeChecked()
  })

  it('draws a note marked as a mistake of the sheet in its own colour', async () => {
    const { responsesByPath } = renderReviewPage({ reviewState: sampleReviewState() })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/sheet-mistakes`, {
      status: 200,
      body: { element_ids: ['P1-pg1-m1-v1-e2'] },
    })

    const drawnScore = await screen.findByTestId('rendered-score')

    await vi.waitFor(() => expect(drawnScore.querySelector('[data-sheet-mistake]')).not.toBeNull())
  })

  it('saves a syllable typed after L', async () => {
    const { fakeFetch } = renderReviewPage({ reviewState: sampleReviewState() })
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    await screen.findByRole('textbox', { name: /Syllable/ })

    await userEvent.keyboard('lKy-{Enter}')

    await vi.waitFor(() => {
      const paths = fakeFetch.mock.calls.map(([request]) => new URL(request.url).pathname)
      expect(paths).toContain(`/api/v1/jobs/${JOB.id}/note-syllables`)
    })
  })

  it('goes to the words field with Alt+Shift+T', async () => {
    renderReviewPage({ reviewState: sampleReviewState() })
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    const field = await screen.findByRole('textbox', { name: /Words/ })

    await userEvent.keyboard('{Alt>}{Shift>}T{/Shift}{/Alt}')

    expect(field).toHaveFocus()
  })

  it('saves a staccato put on with Shift+S', async () => {
    const { fakeFetch } = renderReviewPage({ reviewState: sampleReviewState() })
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    await screen.findByRole('button', { name: 'Staccato' })

    await userEvent.keyboard('S')

    await vi.waitFor(() => {
      const paths = fakeFetch.mock.calls.map(([request]) => new URL(request.url).pathname)
      expect(paths).toContain(`/api/v1/jobs/${JOB.id}/note-articulations`)
    })
    expect(screen.getByRole('button', { name: 'Staccato' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('says when the server refuses a changed note', async () => {
    const reviewState = sampleReviewState({ open_issues: [NOTE_ISSUE] })
    const { responsesByPath } = renderReviewPage({ reviewState })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/note-corrections`, {
      status: 422,
      body: { error: { code: 'invalid_request', message: 'That cannot be written.' } },
    })
    const drawnScore = await screen.findByTestId('rendered-score')
    await userEvent.click(noteIn(drawnScore))
    await screen.findByText('G4, quarter')

    await userEvent.keyboard('{ArrowDown}')

    expect(await screen.findByRole('alert')).toHaveTextContent('That cannot be written.')
    expect(screen.getByText('G4, quarter')).toBeInTheDocument()
  })

  it('says so while the score is still being checked', async () => {
    renderReviewPage({ reviewState: sampleReviewState({ is_rechecking: true }) })

    expect(await screen.findByRole('status')).toHaveTextContent('The score is still being checked.')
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
    const settledReviewState = sampleReviewState({ score_version: 2, open_issues: [] })
    const { responsesByPath } = renderReviewPage({
      job: retryingJob,
      reviewState: retryingReviewState,
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Page 2 is being read again.')

    responsesByPath.set(`/api/v1/jobs/${JOB.id}`, { status: 200, body: JOB })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/review`, {
      status: 200,
      body: settledReviewState,
    })
    responsesByPath.set(`/api/v1/jobs/${JOB.id}/score.musicxml?version=2`, {
      status: 200,
      text: MUSICXML,
    })
    await vi.advanceTimersByTimeAsync(REVIEW_POLL_INTERVAL_MILLISECONDS)

    expect(await screen.findByText('No open issues left.')).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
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

  it('counts each coloured note once and offers Undo above the score', async () => {
    const doubtsOnOneNote = [NOTE_ISSUE, { ...NOTE_ISSUE, issue_id: 'another-doubt' }]
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: doubtsOnOneNote }) })

    expect(await screen.findByRole('button', { name: 'Undo' })).toBeEnabled()
    expect(screen.getByText('1 coloured note')).toBeInTheDocument()
  })

  it('selects a clicked bar, stretches with Shift and clears with Escape', async () => {
    const user = userEvent.setup()
    renderReviewPage({ reviewState: sampleReviewState({ open_issues: [] }) })
    const drawnScore = await screen.findByTestId('rendered-score')
    await waitFor(() => expect(drawnScore.querySelectorAll('g.measure')).toHaveLength(2))
    const { firstBar, secondBar } = drawnBarsOf(drawnScore)

    await user.click(firstBar)
    expect(screen.getByRole('region', { name: 'Selection' })).toHaveTextContent('Bar 1')
    await user.keyboard('{Shift>}')
    await user.click(secondBar)
    await user.keyboard('{/Shift}')

    expect(screen.getByRole('region', { name: 'Selection' })).toHaveTextContent('Bars 1–2')
    expect(secondBar).toHaveAttribute('data-selected-bar')
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('region', { name: 'Selection' })).not.toBeInTheDocument()
  })
})
