import { useId, useState } from 'react'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { IssuePanel } from './IssuePanel.tsx'
import { pageHighlightOfIssue, scoreHighlightIdOfIssue } from './issueHighlights.ts'
import { selectedIssueOf } from './issueSelection.ts'
import { PageImageView } from './PageImageView.tsx'
import { describePagesBeingReadAgain, pageNumbersBeingReadAgain } from './pagesBeingReadAgain.ts'
import { RenderedScorePane } from './RenderedScorePane.tsx'
import styles from './ReviewWorkspace.module.css'

const FIRST_PAGE_NUMBER = 1

type ReviewWorkspaceProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
}

/** The loaded review: page image beside the drawn score, issue panel below. */
export function ReviewWorkspace({ job, reviewState }: ReviewWorkspaceProps) {
  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null)
  // A page the user browsed to with the page buttons; selecting an issue shows the issue's page.
  const [browsedPageNumber, setBrowsedPageNumber] = useState<number | null>(null)
  const pageImageHeadingId = useId()
  const renderedScoreHeadingId = useId()
  const issuesHeadingId = useId()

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
        <section aria-labelledby={pageImageHeadingId}>
          <h2 id={pageImageHeadingId}>Uploaded sheet</h2>
          <PageImageView
            jobId={job.id}
            pageNumber={shownPageNumber}
            pageCount={job.page_count ?? job.pages.length}
            highlight={pageHighlight}
            onShowPage={setBrowsedPageNumber}
          />
        </section>
        <section aria-labelledby={renderedScoreHeadingId}>
          <h2 id={renderedScoreHeadingId}>Transcribed score</h2>
          <RenderedScorePane
            jobId={job.id}
            scoreVersion={reviewState.score_version}
            highlightedElementId={highlightedElementId}
          />
        </section>
      </div>
      <section aria-labelledby={issuesHeadingId}>
        <h2 id={issuesHeadingId}>Issues</h2>
        <IssuePanel
          openIssues={openIssues}
          selectedIssue={selectedIssue}
          onSelectIssue={selectIssue}
        />
      </section>
    </>
  )
}
