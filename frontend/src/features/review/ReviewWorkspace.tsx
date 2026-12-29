import { useId, useMemo, useState } from 'react'

import type { DecisionKind, JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { pageImageUrl } from '../../api/review.ts'
import { Notice } from '../../components/Notice.tsx'
import { HistoryList } from '../history/HistoryList.tsx'
import { CurrentIssue } from './CurrentIssue.tsx'
import { doubtfulElementsOfIssues } from './doubtMarks.ts'
import { DownloadUnfinished } from './DownloadUnfinished.tsx'
import { FinishReview } from './FinishReview.tsx'
import { IssueActions } from './IssueActions.tsx'
import { availableIssueActions } from './availableIssueActions.ts'
import { pageHighlightOfIssue, scoreHighlightIdsOfIssue } from './issueHighlights.ts'
import { IssuePanel } from './IssuePanel.tsx'
import { PageButtons } from './PageButtons.tsx'
import { PageImageView } from './PageImageView.tsx'
import { PartSheetPane } from './PartSheetPane.tsx'
import { casesFirst, splitByHandling } from './handledIssues.ts'
import { issuesOfPart, partNamesOfIssues } from './partFilter.ts'
import { describePagesBeingReadAgain, pageNumbersBeingReadAgain } from './pagesBeingReadAgain.ts'
import { RenderedScorePane } from './RenderedScorePane.tsx'
import { ReviewPane } from './ReviewPane.tsx'
import type { ReviewShortcut } from './reviewShortcuts.ts'
import styles from './ReviewWorkspace.module.css'
import { useIssueSelection } from './useIssueSelection.ts'
import { useOtherChanges } from './useOtherChanges.ts'
import { useReviewActions } from './useReviewActions.ts'
import { useReviewShortcuts } from './useReviewShortcuts.ts'

type ReviewWorkspaceProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
}

/**
 * The loaded review: notices, then the sidebar with the open issues and the finish block, and the
 * main area with the page image beside the drawn score and the current issue below them.
 */
export function ReviewWorkspace({ job, reviewState }: ReviewWorkspaceProps) {
  const issuesHeadingId = useId()
  const [chosenPartName, setChosenPartName] = useState<string | null>(null)
  const partNames = partNamesOfIssues(reviewState.open_issues)
  // A part whose last issue is gone is forgotten, so a later one does not narrow the list again.
  if (chosenPartName !== null && !partNames.includes(chosenPartName)) {
    setChosenPartName(null)
  }
  const openIssues = casesFirst(
    issuesOfPart({ openIssues: reviewState.open_issues, partName: chosenPartName }),
  )
  // All of them, so that choosing a part in the list does not hide doubts in the score.
  const doubtfulElements = useMemo(
    () => doubtfulElementsOfIssues(reviewState.open_issues),
    [reviewState.open_issues],
  )
  const selection = useIssueSelection(openIssues)
  const reviewActions = useReviewActions(job.id)
  const otherChanges = useOtherChanges({ jobId: job.id, scoreVersion: reviewState.score_version })

  const { selectedIssue } = selection
  const pageHighlight = selectedIssue === null ? null : pageHighlightOfIssue(selectedIssue)
  const highlightedElementIds = useMemo(
    () => (selectedIssue === null ? [] : scoreHighlightIdsOfIssue(selectedIssue)),
    [selectedIssue],
  )
  const retriedPageNumbers = pageNumbersBeingReadAgain(job)
  // Decisions, retries and finishing need `ready_for_review`; the backend answers 409 otherwise.
  const isReadyForDecisions =
    job.state === 'ready_for_review' &&
    reviewState.job_state === 'ready_for_review' &&
    !reviewActions.isPending

  function decideSelectedIssue(kind: DecisionKind, fixIndex?: number): void {
    if (selectedIssue === null) {
      return
    }
    const decidedIssueId = selectedIssue.issue_id
    reviewActions.decideIssue(
      { issueId: decidedIssueId, kind, scoreVersion: reviewState.score_version, fixIndex },
      {
        onSuccess: (reviewStateAfter) =>
          selection.selectIssueAfterDecision({
            decidedIssueId,
            openIssuesAfter: casesFirst(
              issuesOfPart({
                openIssues: reviewStateAfter.open_issues,
                partName: chosenPartName,
              }),
            ),
          }),
      },
    )
  }

  /** Choosing a part selects an issue again, so that both views show what the list selects. */
  function choosePart(partName: string | null): void {
    const issuesShown = casesFirst(issuesOfPart({ openIssues: reviewState.open_issues, partName }))
    const issueStillShown = issuesShown.find((issue) => issue.issue_id === selectedIssue?.issue_id)
    setChosenPartName(partName)
    selection.selectIssue((issueStillShown ?? issuesShown[0])?.issue_id ?? null)
  }

  function retryPage(pageNumber: number): void {
    reviewActions.retryPage(pageNumber)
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
        <Notice tone="info" role="status">
          {describePagesBeingReadAgain(retriedPageNumbers)}
        </Notice>
      )}
      {reviewState.is_checking_part_sheets && (
        <Notice tone="info" role="status">
          The AI is checking a part sheet against the score. Some issues may still disappear.
        </Notice>
      )}
      {reviewState.is_rechecking && (
        <Notice tone="info" role="status">
          The score is still being checked. Suggestions and some issues come back when it is done.
        </Notice>
      )}
      {reviewActions.actionError !== null && (
        <Notice tone="error" role="alert">
          {reviewActions.actionError}
        </Notice>
      )}
      <div className={styles.layout}>
        <section className={styles.sidebar} aria-labelledby={issuesHeadingId}>
          <h2 id={issuesHeadingId} className={styles.sidebarHeading}>
            Issues
          </h2>
          <IssuePanel
            openIssues={openIssues}
            openIssueCount={splitByHandling(reviewState.open_issues).cases.length}
            partNames={partNames}
            chosenPartName={chosenPartName}
            onChoosePart={choosePart}
            selectedIssue={selectedIssue}
            onSelectIssue={selection.selectIssue}
          />
          <div className={styles.finish}>
            <FinishReview
              failedPageNumbers={reviewState.failed_page_numbers}
              isDisabled={!isReadyForDecisions}
              onFinish={() => reviewActions.finishReview()}
            />
            {job.state === 'ready_for_review' && (
              <DownloadUnfinished
                jobId={job.id}
                failedPageNumbers={reviewState.failed_page_numbers}
              />
            )}
          </div>
          <HistoryList
            jobId={job.id}
            scoreVersion={reviewState.score_version}
            canChange={isReadyForDecisions}
            prepareChange={otherChanges.prepareChange}
          />
        </section>
        <div className={styles.mainArea}>
          <div className={styles.panes}>
            <div
              className={
                selectedIssue?.part_sheet_place == null ? styles.pageColumn : styles.stackedPages
              }
            >
              <ReviewPane
                title="Uploaded sheet"
                headerControls={
                  <PageButtons
                    pageNumber={selection.shownPageNumber}
                    pageCount={job.page_count ?? job.pages.length}
                    onShowPage={selection.showPage}
                  />
                }
              >
                <PageImageView
                  imageUrl={pageImageUrl({ jobId: job.id, pageNumber: selection.shownPageNumber })}
                  imageDescription={`Page ${selection.shownPageNumber} of the uploaded sheet`}
                  pageNumber={selection.shownPageNumber}
                  highlight={pageHighlight}
                />
              </ReviewPane>
              {selectedIssue?.part_sheet_place != null && (
                <PartSheetPane jobId={job.id} place={selectedIssue.part_sheet_place} />
              )}
            </div>
            <ReviewPane title="Transcribed score">
              <RenderedScorePane
                jobId={job.id}
                scoreVersion={reviewState.score_version}
                aiRevision={reviewState.ai_revision}
                highlightedElementIds={highlightedElementIds}
                doubtfulElements={doubtfulElements}
                correctedElementIds={reviewState.corrected_element_ids}
                openIssues={reviewState.open_issues}
                otherChangeCount={otherChanges.changeCount}
              />
            </ReviewPane>
          </div>
          {selectedIssue !== null && (
            <CurrentIssue issue={selectedIssue}>
              <IssueActions
                issue={selectedIssue}
                isDisabled={!isReadyForDecisions}
                onAccept={() => decideSelectedIssue('accept')}
                onAcceptOtherFix={(fixIndex) => decideSelectedIssue('accept', fixIndex)}
                onKeep={() => decideSelectedIssue('keep')}
                onRetryPage={retryPage}
              />
            </CurrentIssue>
          )}
        </div>
      </div>
    </>
  )
}
