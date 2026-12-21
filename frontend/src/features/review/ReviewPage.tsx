import { useState } from 'react'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { IssuePanel } from './IssuePanel.tsx'
import { pageHighlightOfIssue, scoreHighlightIdOfIssue } from './issueHighlights.ts'
import { selectedIssueOf } from './issueSelection.ts'
import { PageImageView } from './PageImageView.tsx'
import { describePagesBeingReadAgain, pageNumbersBeingReadAgain } from './pagesBeingReadAgain.ts'
import { RenderedScoreView } from './RenderedScoreView.tsx'
import styles from './ReviewPage.module.css'
import { useRenderedScore, useReviewedJob, useReviewState } from './useReviewData.ts'

const FIRST_PAGE_NUMBER = 1

type ReviewPageProps = {
  jobId: string
}

/** The drawn score of the current version, or what keeps it from being shown. */
function RenderedScorePane({
  jobId,
  scoreVersion,
  highlightedElementId,
}: {
  jobId: string
  scoreVersion: number
  highlightedElementId: string | null
}) {
  const renderedScoreQuery = useRenderedScore({ jobId, scoreVersion })
  if (renderedScoreQuery.isError) {
    return <p role="alert">The score could not be drawn.</p>
  }
  if (renderedScoreQuery.data === undefined) {
    return <p>Drawing the score…</p>
  }
  return (
    <RenderedScoreView
      svgPages={renderedScoreQuery.data}
      highlightedElementId={highlightedElementId}
    />
  )
}

/** The loaded review: page image beside the drawn score, issue panel below. */
function ReviewWorkspace({
  job,
  reviewState,
}: {
  job: JobResponse
  reviewState: ReviewStateResponse
}) {
  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null)
  // A page the user browsed to with the page buttons; selecting an issue shows the issue's page.
  const [browsedPageNumber, setBrowsedPageNumber] = useState<number | null>(null)

  const openIssues = reviewState.open_issues
  const selectedIssue = selectedIssueOf({ openIssues, selectedIssueId })
  const shownPageNumber = browsedPageNumber ?? selectedIssue?.page_number ?? FIRST_PAGE_NUMBER
  const pageHighlight = selectedIssue === null ? null : pageHighlightOfIssue(selectedIssue)
  const highlightedElementId =
    selectedIssue === null ? null : scoreHighlightIdOfIssue(selectedIssue)
  const retriedPageNumbers = pageNumbersBeingReadAgain(job)

  function selectIssue(issueId: string): void {
    setSelectedIssueId(issueId)
    setBrowsedPageNumber(null)
  }

  return (
    <>
      {retriedPageNumbers.length > 0 && (
        <p role="status" className={styles.notice}>
          {describePagesBeingReadAgain(retriedPageNumbers)}
        </p>
      )}
      <div className={styles.views}>
        <section aria-labelledby="page-image-heading">
          <h2 id="page-image-heading">Uploaded sheet</h2>
          <PageImageView
            jobId={job.id}
            pageNumber={shownPageNumber}
            pageCount={job.page_count ?? job.pages.length}
            highlight={pageHighlight}
            onShowPage={setBrowsedPageNumber}
          />
        </section>
        <section aria-labelledby="rendered-score-heading">
          <h2 id="rendered-score-heading">Transcribed score</h2>
          <RenderedScorePane
            jobId={job.id}
            scoreVersion={reviewState.score_version}
            highlightedElementId={highlightedElementId}
          />
        </section>
      </div>
      <section aria-labelledby="issues-heading">
        <h2 id="issues-heading">Issues</h2>
        <IssuePanel
          openIssues={openIssues}
          selectedIssue={selectedIssue}
          onSelectIssue={selectIssue}
        />
      </section>
    </>
  )
}

/**
 * The review screen of one job (view only): the page image with the issue's spot, the score
 * drawn by Verovio with the issue's note or measure, and the open issues.
 */
export function ReviewPage({ jobId }: ReviewPageProps) {
  const jobQuery = useReviewedJob(jobId)
  const reviewStateQuery = useReviewState(jobId)

  const loadError = jobQuery.error ?? reviewStateQuery.error
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <a href="/">Back to uploads</a>
        <h1>Review {jobQuery.data?.upload_file_name ?? ''}</h1>
      </header>
      {loadError !== null && (
        <p role="alert">The review could not be loaded: {loadError.message}</p>
      )}
      {loadError === null &&
        (jobQuery.data === undefined || reviewStateQuery.data === undefined) && (
          <p>Loading the review…</p>
        )}
      {jobQuery.data !== undefined && reviewStateQuery.data !== undefined && (
        <ReviewWorkspace job={jobQuery.data} reviewState={reviewStateQuery.data} />
      )}
    </div>
  )
}
