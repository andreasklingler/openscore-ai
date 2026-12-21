import { useId } from 'react'

import type { DecisionKind, JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { FinishReview } from './FinishReview.tsx'
import { IssueActions } from './IssueActions.tsx'
import { availableIssueActions } from './availableIssueActions.ts'
import { pageHighlightOfIssue, scoreHighlightIdOfIssue } from './issueHighlights.ts'
import { IssuePanel } from './IssuePanel.tsx'
import { PageImageView } from './PageImageView.tsx'
import { describePagesBeingReadAgain, pageNumbersBeingReadAgain } from './pagesBeingReadAgain.ts'
import { RenderedScorePane } from './RenderedScorePane.tsx'
import type { ReviewShortcut } from './reviewShortcuts.ts'
import styles from './ReviewWorkspace.module.css'
import { useIssueSelection } from './useIssueSelection.ts'
import { useReviewActions } from './useReviewActions.ts'
import { useReviewShortcuts } from './useReviewShortcuts.ts'

type ReviewWorkspaceProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
}

/** The loaded review: page image beside the drawn score, issue panel with its buttons below. */
export function ReviewWorkspace({ job, reviewState }: ReviewWorkspaceProps) {
  const pageImageHeadingId = useId()
  const renderedScoreHeadingId = useId()
  const issuesHeadingId = useId()
  const openIssues = reviewState.open_issues
  const selection = useIssueSelection(openIssues)
  const reviewActions = useReviewActions(job.id)

  const { selectedIssue } = selection
  const pageHighlight = selectedIssue === null ? null : pageHighlightOfIssue(selectedIssue)
  const highlightedElementId =
    selectedIssue === null ? null : scoreHighlightIdOfIssue(selectedIssue)
  const retriedPageNumbers = pageNumbersBeingReadAgain(job)
  // Decisions, retries and finishing need `ready_for_review`; the backend answers 409 otherwise.
  const isReadyForDecisions =
    job.state === 'ready_for_review' &&
    reviewState.job_state === 'ready_for_review' &&
    !reviewActions.isPending

  function decideSelectedIssue(kind: DecisionKind): void {
    if (selectedIssue === null) {
      return
    }
    const decidedIssueId = selectedIssue.issue_id
    reviewActions.decideIssue(
      { jobId: job.id, issueId: decidedIssueId, kind, scoreVersion: reviewState.score_version },
      {
        onSuccess: (reviewStateAfter) =>
          selection.selectIssueAfterDecision({
            decidedIssueId,
            openIssuesAfter: reviewStateAfter.open_issues,
          }),
      },
    )
  }

  function retryPage(pageNumber: number): void {
    reviewActions.retryPage({ jobId: job.id, pageNumber })
  }

  function runShortcut(shortcut: ReviewShortcut): void {
    if (shortcut === 'next_issue') {
      selection.selectNeighbourIssue('next')
      return
    }
    if (shortcut === 'previous_issue') {
      selection.selectNeighbourIssue('previous')
      return
    }
    if (selectedIssue === null || !isReadyForDecisions) {
      return
    }
    const { canAccept, canKeep } = availableIssueActions(selectedIssue)
    if (shortcut === 'accept' && canAccept) {
      decideSelectedIssue('accept')
    }
    if (shortcut === 'keep' && canKeep) {
      decideSelectedIssue('keep')
    }
  }

  useReviewShortcuts(runShortcut)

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
            pageNumber={selection.shownPageNumber}
            pageCount={job.page_count ?? job.pages.length}
            highlight={pageHighlight}
            onShowPage={selection.showPage}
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
        {reviewActions.actionError !== null && <p role="alert">{reviewActions.actionError}</p>}
        <IssuePanel
          openIssues={openIssues}
          selectedIssue={selectedIssue}
          onSelectIssue={selection.selectIssue}
          issueActions={
            selectedIssue !== null && (
              <IssueActions
                issue={selectedIssue}
                isDisabled={!isReadyForDecisions}
                onAccept={() => decideSelectedIssue('accept')}
                onKeep={() => decideSelectedIssue('keep')}
                onRetryPage={retryPage}
              />
            )
          }
        />
        <FinishReview
          failedPageNumbers={reviewState.failed_page_numbers}
          isDisabled={!isReadyForDecisions}
          onFinish={() => reviewActions.finishReview(job.id)}
        />
      </section>
    </>
  )
}
